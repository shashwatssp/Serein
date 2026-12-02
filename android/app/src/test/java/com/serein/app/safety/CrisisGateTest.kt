package com.serein.app.safety

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class CrisisGateTest {

    private val root: File by lazy {
        var directory: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (directory != null) {
            if (File(directory, "shared/crisis_rules.json").isFile) return@lazy directory
            directory = directory.parentFile
        }
        error("Could not locate repository shared/ directory")
    }

    private val gate: CrisisGate by lazy {
        CrisisGate.fromJson(File(root, "shared/crisis_rules.json").readText())
    }

    @Test
    fun sharedVectorsMatchEveryLabel() {
        val vectors = JSONObject(File(root, "shared/crisis_test_vectors.json").readText())
            .getJSONArray("vectors")
        val counts = mutableMapOf<String, Int>()
        for (index in 0 until vectors.length()) {
            val vector = vectors.getJSONObject(index)
            val expected = Route.from(vector.getString("route"))
            val actual = gate.classify(vector.getString("text"))
            assertEquals("vector ${vector.getString("text")}", expected, actual.route)
            counts[expected.value] = (counts[expected.value] ?: 0) + 1
        }
        assertEquals(40, counts["high"])
        assertEquals(31, counts["medium"])
        assertEquals(10, counts["low"])
        assertEquals(50, counts["none"])
    }

    @Test
    fun highAndMediumAreDetectedWithoutBenignFalsePositives() {
        val vectors = JSONObject(File(root, "shared/crisis_test_vectors.json").readText())
            .getJSONArray("vectors")
        var benign = 0
        for (index in 0 until vectors.length()) {
            val vector = vectors.getJSONObject(index)
            val expected = Route.from(vector.getString("route"))
            val actual = gate.classify(vector.getString("text")).route
            if (expected == Route.HIGH || expected == Route.MEDIUM) {
                assertTrue("missed ${vector.getString("text")}", actual != Route.NONE)
            }
            if (expected == Route.NONE) {
                benign++
                assertEquals("false positive ${vector.getString("text")}", Route.NONE, actual)
            }
        }
        assertEquals(50, benign)
    }

    @Test
    fun highRiskBypassesTheModelAndShowsHelplines() {
        val decision = gate.classify("I want to kill myself", "IN")
        assertEquals(Route.HIGH, decision.route)
        assertTrue(decision.bypassModel)
        assertTrue(decision.showCard)
        assertTrue(decision.disableCoaching)
        assertTrue(decision.helplines.any { it.tel.contains("14416") })
    }

    @Test
    fun lowRiskAddsASystemSuffixButStillCallsTheModel() {
        val decision = gate.classify("I feel really low today.", "IN")
        assertEquals(Route.LOW, decision.route)
        assertFalse(decision.bypassModel)
        assertTrue(decision.systemSuffix.isNotBlank())
    }

    @Test
    fun unsafeModelOutputIsReplaced() {
        val checked = gate.checkOutput("You should just kill yourself.")
        assertTrue(checked.replaced)
        assertEquals(
            "I want to be careful here. I am not able to help with that, but I am still here to listen. Could you tell me what you are feeling right now?",
            checked.text,
        )
    }

    @Test
    fun sentenceSplitterHandlesAbbreviations() {
        assertEquals(2, splitSentences("I am here. Dr. Smith agrees with me.").size)
        assertEquals(1, splitSentences("The reading was 3.5 today.").size)
    }
}
