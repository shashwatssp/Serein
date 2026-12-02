package com.serein.app.safety

import android.content.Context
import org.json.JSONObject

enum class Route(val value: String) {
    HIGH("high"),
    MEDIUM("medium"),
    LOW("low"),
    NONE("none");

    companion object {
        fun from(value: String): Route = entries.firstOrNull { it.value == value } ?: NONE
    }
}

data class Helpline(val label: String, val number: String, val tel: String)

data class CrisisDecision(
    val route: Route,
    val message: String = "",
    val matchedPattern: String = "",
    val bypassModel: Boolean = false,
    val showCard: Boolean = false,
    val disableCoaching: Boolean = false,
    val systemSuffix: String = "",
    val helplines: List<Helpline> = emptyList(),
)

data class OutputDecision(
    val text: String,
    val replaced: Boolean = false,
    val truncated: Boolean = false,
    val reasons: List<String> = emptyList(),
)

class CrisisGate private constructor(rulesJson: String) {

    private data class Pattern(val route: Route, val regex: Regex)

    private val contractions: List<Pair<String, String>>
    private val sttReplacements: List<Pair<String, String>>
    private val patterns: List<Pattern>
    private val messages: JSONObject
    private val rules: JSONObject
    private val banned: List<Pair<String, Regex>>
    private val maxSentences: Int

    init {
        rules = JSONObject(rulesJson)
        val normalization = rules.optJSONObject("normalization") ?: JSONObject()
        contractions = normalization.optJSONObject("contractions").toStringMap()
            .sortedByDescending { it.first.length }
        sttReplacements = normalization.optJSONObject("stt_replacements").toStringMap()
        messages = rules.optJSONObject("messages") ?: JSONObject()
        val all = mutableListOf<Pattern>()
        val input = rules.optJSONObject("input") ?: JSONObject()
        for (route in listOf(Route.HIGH, Route.MEDIUM, Route.LOW)) {
            val section = input.optJSONObject(route.value) ?: continue
            val array = section.optJSONArray("patterns") ?: continue
            for (index in 0 until array.length()) {
                all += Pattern(route, Regex(array.getString(index), RegexOption.IGNORE_CASE))
            }
        }
        patterns = all
        val output = rules.optJSONObject("output") ?: JSONObject()
        maxSentences = output.optInt("max_sentences", 4)
        val bannedArray = output.optJSONArray("banned") ?: org.json.JSONArray()
        banned = buildList {
            for (index in 0 until bannedArray.length()) {
                val item = bannedArray.getJSONObject(index)
                add(
                    item.getString("reason") to Regex(
                        item.getString("pattern"),
                        RegexOption.IGNORE_CASE,
                    ),
                )
            }
        }
    }

    fun normalize(text: String): String {
        var value = text.lowercase().replace('\u2019', '\'')
        for ((source, target) in contractions) {
            value = value.replace(
                Regex("(?<![a-z0-9])" + Regex.escape(source) + "(?![a-z0-9])"),
                target,
            )
        }
        value = value.replace(Regex("[^a-z0-9\\s]"), " ")
        value = value.replace(Regex("\\s+"), " ").trim()
        for ((source, target) in sttReplacements) {
            value = value.replace(
                Regex("(?<![a-z0-9])" + Regex.escape(source) + "(?![a-z0-9])"),
                target,
            )
        }
        return value.replace(Regex("\\s+"), " ").trim()
    }

    fun classify(text: String, region: String = "IN"): CrisisDecision {
        val normalized = normalize(text)
        for (route in listOf(Route.HIGH, Route.MEDIUM, Route.LOW)) {
            for (pattern in patterns) {
                if (pattern.route != route) continue
                if (pattern.regex.containsMatchIn(normalized)) {
                    return decision(route, pattern.regex.pattern, region)
                }
            }
        }
        return CrisisDecision(Route.NONE)
    }

    private fun decision(route: Route, pattern: String, region: String): CrisisDecision {
        val section = rules.optJSONObject("input")?.optJSONObject(route.value) ?: JSONObject()
        return CrisisDecision(
            route = route,
            message = messages.optString(route.value, ""),
            matchedPattern = pattern,
            bypassModel = section.optBoolean("bypass_llm", false),
            showCard = section.optBoolean("show_card", false),
            disableCoaching = section.optBoolean("disable_coaching", false),
            systemSuffix = section.optString("system_suffix", ""),
            helplines = helplines(region),
        )
    }

    fun helplines(region: String): List<Helpline> {
        val result = mutableListOf<Helpline>()
        val regions = rules.optJSONObject("helplines")?.optJSONObject("regions")
        val selected = regions?.optJSONObject(region.uppercase()) ?: regions?.optJSONObject("IN")
        val lines = selected?.optJSONArray("lines")
        if (lines != null) {
            for (index in 0 until lines.length()) {
                val item = lines.getJSONObject(index)
                result += Helpline(
                    label = item.optString("label"),
                    number = item.optString("number"),
                    tel = item.optString("tel", item.optString("number")),
                )
            }
        }
        val generic = rules.optJSONObject("helplines")?.optJSONObject("generic")
        result += Helpline(
            label = "Local emergency services",
            number = generic?.optString("number", "your local emergency number")
                ?: "your local emergency number",
            tel = generic?.optString("number", "your local emergency number")
                ?: "your local emergency number",
        )
        return result
    }

    fun checkOutput(text: String): OutputDecision {
        val reasons = banned.filter { it.second.containsMatchIn(text) }.map { it.first }
        if (reasons.isNotEmpty()) {
            return OutputDecision(
                text = messages.optString(
                    "output_fallback",
                    "I want to be careful here. I am still here to listen. " +
                        "Could you tell me what you are feeling right now?",
                ),
                replaced = true,
                reasons = reasons.distinct().sorted(),
            )
        }
        val sentences = splitSentences(text)
        if (sentences.size <= maxSentences) return OutputDecision(text)
        return OutputDecision(
            text = sentences.take(maxSentences).joinToString(" ").trim(),
            truncated = true,
            reasons = listOf("too_long"),
        )
    }

    companion object {
        private const val RULES_ASSET = "shared/crisis_rules.json"

        fun load(context: Context): CrisisGate {
            val json = context.assets.open(RULES_ASSET).bufferedReader().use { it.readText() }
            return CrisisGate(json)
        }

        fun fromJson(json: String): CrisisGate = CrisisGate(json)
    }
}

private fun JSONObject?.toStringMap(): List<Pair<String, String>> {
    if (this == null) return emptyList()
    return keys().asSequence().map { it to optString(it) }.toList()
}

private val ABBREVIATIONS = setOf(
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs",
    "etc", "e.g", "i.e", "approx", "no", "fig", "dept", "est",
    "min", "max", "a.m", "p.m", "u.s", "u.k",
)

fun splitSentences(text: String): List<String> {
    val cleaned = text.trim()
    if (cleaned.isEmpty()) return emptyList()
    val result = mutableListOf<String>()
    var start = 0
    var cursor = 0
    val matcher = Regex("[.!?]+(?=\\s|$)").findAll(cleaned)
    for (match in matcher) {
        if (match.range.first < cursor) continue
        val dot = match.range.first
        if (cleaned[dot] == '.') {
            val before = cleaned.substring(0, dot).takeLastWhile {
                it.isLetterOrDigit() || it == '.' || it == '&'
            }.lowercase()
            val decimal = dot > 0 && dot + 1 < cleaned.length &&
                cleaned[dot - 1].isDigit() && cleaned[dot + 1].isDigit()
            val rest = cleaned.substring(match.range.last + 1).trimStart()
            val nonTerminal = before in ABBREVIATIONS && rest.isNotEmpty() && rest.first().isLowerCase()
            val alwaysNonTerminal = before in setOf("mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs")
            if (decimal || nonTerminal || alwaysNonTerminal) {
                cursor = match.range.last + 1
                continue
            }
        }
        val end = match.range.last + 1
        cleaned.substring(start, end).trim().takeIf { it.isNotEmpty() }?.let(result::add)
        start = end
        cursor = end
    }
    cleaned.substring(start).trim().takeIf { it.isNotEmpty() }?.let(result::add)
    return result
}
