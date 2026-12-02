package com.serein.app.llm

import android.content.Context

data class ChatTurn(val role: String, val text: String)

class PromptBuilder(context: Context) {

    private val systemPrompt: String =
        context.assets.open("shared/system_prompt.txt").bufferedReader().use { it.readText() }.trim()

    fun build(turns: List<ChatTurn>, systemSuffix: String = "", budget: Int = 6_000): String {
        val system = buildString {
            append(systemPrompt)
            if (systemSuffix.isNotBlank()) {
                append("\n\n")
                append(systemSuffix.trim())
            }
        }
        val selected = mutableListOf<ChatTurn>()
        var used = system.length
        for (turn in turns.asReversed()) {
            val cost = turn.text.length + 24
            if (used + cost > budget && selected.isNotEmpty()) break
            selected.add(turn)
            used += cost
        }
        selected.reverse()
        return buildString {
            append("<|begin_of_text|>")
            append("<|start_header_id|>system<|end_header_id|>\n\n")
            append(system)
            append("<|eot_id|>")
            for (turn in selected) {
                append("<|start_header_id|>")
                append(if (turn.role == "assistant") "assistant" else "user")
                append("<|end_header_id|>\n\n")
                append(turn.text.trim())
                append("<|eot_id|>")
            }
            append("<|start_header_id|>assistant<|end_header_id|>\n\n")
        }
    }
}
