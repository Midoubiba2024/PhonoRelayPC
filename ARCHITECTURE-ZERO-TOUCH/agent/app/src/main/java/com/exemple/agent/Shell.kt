package com.exemple.agent

import android.app.PendingIntent
import android.app.admin.DevicePolicyManager
import android.content.Context
import android.content.Intent

/**
 * Exécution de commandes en root, et injection d'entrées.
 *
 * L'agent est installé en priv-app : INJECT_EVENTS peut être accordée, mais le
 * binaire `input` reste le chemin le plus stable d'une version à l'autre. En
 * root on l'utilise ; sinon on retombe sur DevicePolicyManager / am.
 */
object Shell {

    data class Result(val code: Int, val out: String)

    fun root(cmd: String, timeoutMs: Long = 15_000): Result {
        return try {
            val p = ProcessBuilder("su", "-c", cmd).redirectErrorStream(true).start()
            val out = p.inputStream.bufferedReader().use { it.readText() }
            val done = p.waitFor(timeoutMs, java.util.concurrent.TimeUnit.MILLISECONDS)
            if (!done) { p.destroy(); return Result(-1, out + "\n[timeout]") }
            Result(p.exitValue(), out)
        } catch (t: Throwable) {
            Log.e("shell: $cmd", t)
            Result(-1, t.message ?: "échec")
        }
    }

    private fun esc(s: String) = "'" + s.replace("'", "'\\''") + "'"

    fun tap(x: Int, y: Int) = root("input tap $x $y")

    fun swipe(x1: Int, y1: Int, x2: Int, y2: Int, ms: Int) =
        root("input swipe $x1 $y1 $x2 $y2 $ms")

    fun text(s: String) = root("input text ${esc(s)}")

    /** codes : voir `input keyevent --longpress` ; HOME=3, BACK=4, POWER=26, etc. */
    fun key(code: Int) = root("input keyevent $code")

    fun wake(ctx: Context) {
        val pm = ctx.getSystemService(android.os.PowerManager::class.java)
        @Suppress("DEPRECATION")
        pm.newWakeLock(android.os.PowerManager.FULL_WAKE_LOCK or
            android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP, "agent:wake")
            .apply { acquire(8_000) }
        root("input keyevent 224") // KEYCODE_WAKEUP
    }

    fun sleep() = root("input keyevent 223") // KEYCODE_SLEEP

    fun lock(ctx: Context) {
        val dpm = ctx.getSystemService(DevicePolicyManager::class.java)
        val admin = android.app.admin.DeviceAdminReceiver::class.java
        root("input keyevent 223")
        runCatching {
            dpm.lockNow()
        }.onFailure { Log.w("lockNow indisponible", it) }
        admin.name // évite un import inutilisé
    }

    /** Aide mémoire : PendingIntent utile au redémarrage. */
    fun restartIntent(ctx: Context): PendingIntent =
        PendingIntent.getForegroundService(
            ctx, 1,
            Intent(ctx, AgentService::class.java).setAction(AgentService.ACTION_START),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
}
