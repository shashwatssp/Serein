"""CLI entry point.

serein chat    text conversation (fast, no microphone)
serein voice   full duplex voice loop with VAD and barge-in
serein doctor  environment check
serein models  download and verify model files
serein devices list audio devices
serein bench   measure STT/TTS/LLM latency
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .bench import run_bench
from .companion import Companion
from .config import Config, load_config
from .llm.executorch import ExecuTorchEngine, LlmError
from .models import ModelError, ensure_model, load_manifest, missing_models, print_license_summary
from .safety import CrisisGate
from .session import Session, SessionStore
from .voice.audio_io import Microphone, Player, format_devices
from .voice.sentence_splitter import split_sentences
from .voice.stt import SpeechToText
from .voice.tts import TextToSpeech
from .voice.vad import VoiceActivityDetector


def _console():
    from rich.console import Console

    return Console()


def _engine(config: Config) -> ExecuTorchEngine:
    runner = config.engine.executorch_runner
    if not runner:
        raise LlmError(
            "executorch_runner is not set. Build the ExecuTorch v0.5.0 llama runner "
            "and set SEREIN_EXECUTORCH_RUNNER (or executorch_runner in harness/serein.toml)."
        )
    return ExecuTorchEngine(
        runner,
        config.engine.executorch_model,
        config.engine.executorch_tokenizer,
        temperature=config.engine.temperature,
        max_new_tokens=config.engine.max_new_tokens,
    )


def _store(config: Config) -> SessionStore:
    return SessionStore(
        enabled=config.privacy.save_sessions,
        log_dir=config.privacy.log_dir,
    )


def _companion(config: Config, engine: ExecuTorchEngine | None) -> Companion:
    gate = CrisisGate.from_file(config.safety.rules)
    return Companion(
        gate=gate,
        engine=engine,
        session=Session(region=config.safety.region),
        store=_store(config),
        max_context_tokens=config.session.max_context_tokens,
        region=config.safety.region,
    )


def _print_crisis(console, reply) -> None:  # noqa: ANN001
    from rich.panel import Panel

    if reply.show_crisis_card:
        console.print(Panel(reply.text, title="You matter", border_style="red"))
    else:
        console.print(reply.text)


def _chat(config: Config, no_llm: bool) -> int:
    console = _console()
    engine = None if no_llm else _engine(config)
    companion = _companion(config, engine)
    console.print(
        "[bold]Serein[/bold] - a private, on-device companion. "
        "Type /help for commands, /quit to leave."
    )
    try:
        while True:
            try:
                user = console.input("[bold cyan]You[/bold cyan] ").strip()
            except (EOFError, KeyboardInterrupt):
                console.print()
                break
            if not user:
                continue
            if user.startswith("/"):
                command, _, argument = user.partition(" ")
                if command in {"/quit", "/exit", "/q"}:
                    break
                if command == "/help":
                    console.print("/quit  /new  /region IN|US|GB|IE  /save  /devices")
                    continue
                if command == "/new":
                    companion = _companion(config, engine)
                    console.print("[dim]New session.[/dim]")
                    continue
                if command == "/region":
                    region = argument.strip().upper() or "IN"
                    companion = Companion(
                        gate=companion.gate,
                        engine=engine,
                        session=Session(region=region),
                        store=companion.store,
                        max_context_tokens=config.session.max_context_tokens,
                        region=region,
                    )
                    console.print(f"Region set to {region}.")
                    continue
                if command == "/devices":
                    console.print(format_devices())
                    continue
                if command == "/save":
                    path = Path.cwd() / f"serein-session-{companion.session.id}.json"
                    if companion.store is not None:
                        companion.store.export_json(companion.session, path)
                        console.print(f"Exported to {path}")
                    else:
                        console.print("Session saving is disabled.")
                    continue
                console.print(f"[yellow]Unknown command: {command}[/yellow]")
                continue
            try:
                reply = companion.respond(user)
            except LlmError as exc:
                console.print(f"[red]{exc}[/red]")
                continue
            _print_crisis(console, reply)
    finally:
        if engine is not None:
            engine.close()
        if companion.store is not None:
            companion.store.close()
    console.print("[dim]Take care.[/dim]")
    return 0


def _rms(chunk) -> float:  # noqa: ANN001
    import numpy as np

    if chunk is None or len(chunk) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(chunk, dtype=np.float32))))


def _speak_with_barge_in(
    text: str,
    tts: TextToSpeech,
    player: Player,
    microphone: Microphone,
    config: Config,
    console,
) -> bool:  # noqa: ANN001
    barge_threshold = 0.02
    for sentence in split_sentences(text):
        try:
            audio, sample_rate = tts.synthesize(sentence)
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]TTS failed: {exc}[/red]")
            return False
        player.play(audio, sample_rate)
        while player.is_playing:
            chunk = microphone.read(timeout=0.05)
            if _rms(chunk) > barge_threshold:
                player.stop()
                microphone.clear()
                console.print("[dim](you started speaking)[/dim]")
                return True
    player.wait()
    return False


def _voice(config: Config) -> int:
    console = _console()
    engine = _engine(config)
    companion = _companion(config, engine)
    tts = TextToSpeech(
        config.tts.model_dir, speaker_id=config.tts.speaker_id, speed=config.tts.speed
    )
    stt = SpeechToText(config.stt.model_dir, num_threads=config.stt.num_threads)
    vad = VoiceActivityDetector(
        config.root / "models" / "vad" / "silero_vad.onnx",
        sample_rate=config.voice.sample_rate,
        threshold=config.voice.vad_threshold,
        min_silence_seconds=config.voice.vad_min_silence_ms / 1000,
        min_speech_seconds=config.voice.vad_min_speech_ms / 1000,
        window_size=config.voice.vad_window_size,
        max_utterance_seconds=config.voice.max_utterance_seconds,
    )
    player = Player(device=config.voice.output_device)
    microphone = Microphone(
        sample_rate=config.voice.sample_rate,
        block_size=config.voice.vad_window_size,
        device=config.voice.input_device,
    )
    console.print("[bold]Serein[/bold] is listening. Press Ctrl+C to stop.")
    barge_in = False
    try:
        with microphone:
            while True:
                if not barge_in:
                    console.print("[dim]Listening...[/dim]", end="\r")
                utterance = None
                while utterance is None:
                    chunk = microphone.read(timeout=0.5)
                    if chunk is None:
                        continue
                    segments = vad.accept(chunk)
                    if segments:
                        utterance = segments[-1]
                console.print(" " * 20, end="\r")
                started = time.perf_counter()
                text = stt.transcribe(utterance, config.voice.sample_rate)
                if not text:
                    continue
                console.print(
                    f"[bold cyan]You[/bold cyan] {text} [dim]({time.perf_counter() - started:.2f}s)[/dim]"
                )
                reply = companion.respond(text)
                if reply.show_crisis_card:
                    _print_crisis(console, reply)
                else:
                    console.print(f"[bold green]Serein[/bold green] {reply.text}")
                microphone.clear()
                barge_in = _speak_with_barge_in(
                    reply.text, tts, player, microphone, config, console
                )
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped.[/dim]")
    finally:
        player.stop()
        engine.close()
        if companion.store is not None:
            companion.store.close()
    return 0


def _models(config: Config, force: bool) -> int:
    entries = load_manifest()
    missing = missing_models(entries, config.root)
    if not missing and not force:
        print("[green]All models are present and verified.[/green]")
        return 0
    print_license_summary(entries)
    for entry in entries:
        if not force and entry not in missing:
            continue
        try:
            path = ensure_model(entry, config.root, force=force)
        except ModelError as exc:
            print(f"[red]{exc}[/red]", file=sys.stderr)
            return 1
        print(f"[green]ready[/green] {path.relative_to(config.root)}")
    return 0


def _bench(config: Config, no_llm: bool) -> int:
    from rich.table import Table

    console = _console()
    rows = run_bench(config, include_llm=not no_llm)
    table = Table(title="Serein benchmark")
    table.add_column("Stage")
    table.add_column("Seconds", justify="right")
    table.add_column("Detail")
    for row in rows:
        table.add_row(row.name, f"{row.seconds:.2f}", row.detail)
    console.print(table)
    return 0


def _run_script(name: str, argv: list[str]) -> int:
    import runpy

    script = Path(__file__).resolve().parents[2] / "scripts" / name
    sys.argv = [str(script), *argv]
    runpy.run_path(str(script), run_name="__main__")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="serein", description="Private on-device emotional support"
    )
    parser.add_argument("--config", help="path to serein.toml")
    sub = parser.add_subparsers(dest="command")
    chat = sub.add_parser("chat", help="text conversation")
    chat.add_argument("--no-llm", action="store_true", help="exercise the crisis gate only")
    sub.add_parser("voice", help="voice conversation")
    sub.add_parser("doctor", help="environment check")
    models = sub.add_parser("models", help="download and verify models")
    models.add_argument("--force", action="store_true")
    sub.add_parser("devices", help="list audio devices")
    bench = sub.add_parser("bench", help="run local latency benchmarks")
    bench.add_argument("--no-llm", action="store_true")
    args = parser.parse_args(argv)
    config = load_config(args.config)

    if args.command == "chat":
        return _chat(config, args.no_llm)
    if args.command == "voice":
        return _voice(config)
    if args.command == "doctor":
        return _run_script("doctor.py", [])
    if args.command == "models":
        return _models(config, args.force)
    if args.command == "devices":
        print(format_devices())
        return 0
    if args.command == "bench":
        return _bench(config, args.no_llm)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
