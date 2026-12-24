package com.exemple.agent

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.SystemClock

/**
 * Démarrage au boot.
 *
 * Depuis Android 15, un service de type camera/mediaProjection ne peut plus être
 * lancé depuis BOOT_COMPLETED : on démarre donc en `dataSync` et la capture est
 * demandée plus tard, quand le tunnel est monté.
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (Build.VERSION.SDK_INT >= 31 && !isIgnoringBattery(ctx)) {
            Log.w("batterie non exemptée, démarrage reporté")
        }
        if (!start(ctx)) {
            // Report : le système refuse parfois un FGS juste après le boot.
            RetryReceiver.schedule(ctx, 15_000)
        }
    }

    private fun isIgnoringBattery(ctx: Context): Boolean =
        ctx.getSystemService(android.os.PowerManager::class.java)
            .isIgnoringBatteryOptimizations(ctx.packageName)

    private fun start(ctx: Context): Boolean = try {
        ctx.startForegroundService(
            Intent(ctx, AgentService::class.java).setAction(AgentService.ACTION_START)
        )
        true
    } catch (t: Throwable) {
        Log.w("démarrage depuis le boot refusé", t)
        false
    }
}

/** Relance différée, tolérante au Doze. */
class RetryReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        try {
            ctx.startForegroundService(
                Intent(ctx, AgentService::class.java).setAction(AgentService.ACTION_START)
            )
        } catch (t: Throwable) {
            Log.w("reprise différée échouée", t)
            schedule(ctx, 60_000)
        }
    }

    companion object {
        fun schedule(ctx: Context, delayMs: Long) {
            val am = ctx.getSystemService(AlarmManager::class.java)
            val pi = PendingIntent.getBroadcast(
                ctx, 2, Intent(ctx, RetryReceiver::class.java),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            runCatching {
                am.setAndAllowWhileIdle(
                    AlarmManager.ELAPSED_REALTIME_WAKEUP,
                    SystemClock.elapsedRealtime() + delayMs,
                    pi
                )
            }.onFailure { Log.w("alarme refusée", it) }
        }
    }
}
