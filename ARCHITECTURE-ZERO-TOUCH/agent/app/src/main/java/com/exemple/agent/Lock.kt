package com.exemple.agent

import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.os.Build

/**
 * Verrouillage automatique : le désactiver pour de bon.
 *
 * Trois mécanismes se complètent, du plus durable au plus immédiat :
 *   1. Device Owner : setKeyguardDisabled(true) — persiste, et écarte l'écran de
 *      verrouillage déjà affiché depuis l'API 28. Sans effet si un code existe.
 *   2. locksettings set-disabled true — même effet sans Device Owner, mais il
 *      faut retirer le code, et le changement ne s'applique qu'après recréation
 *      de l'écran de verrouillage (redémarrage ou relance de SystemUI).
 *   3. Réglages : délai de verrouillage à zéro, mise en veille neutralisée,
 *      écran maintenu allumé.
 *
 * Conséquence utile : sans code, le stockage est déchiffré par la clé par défaut
 * au démarrage, donc les clés ADB sont lisibles avant tout déverrouillage.
 */
object Lock {

    private const val PREFS = "agent"
    private const val KEY_WANTED = "lock_disabled"

    fun wanted(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        .getBoolean(KEY_WANTED, false)

    private fun remember(ctx: Context, on: Boolean) =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putBoolean(KEY_WANTED, on).apply()

    /** Désactive le verrouillage automatique. `old` : code actuel, si présent. */
    fun off(ctx: Context, old: String?): List<String> {
        val done = mutableListOf<String>()

        // 1. Device Owner, si l'agent l'est
        val dpm = ctx.getSystemService(DevicePolicyManager::class.java)
        val admin = ComponentName(ctx, AdminReceiver::class.java)
        if (dpm.isDeviceOwnerApp(ctx.packageName)) {
            val ok = runCatching { dpm.setKeyguardDisabled(admin, true) }.getOrDefault(false)
            done += if (ok) "device owner : écran de verrouillage désactivé"
            else "device owner : refusé (un code est défini)"
        }

        // 2. réglages de verrouillage
        val oldArg = if (old.isNullOrBlank()) "" else "--old '$old'"
        val set = Shell.root("locksettings set-disabled true $oldArg")
        done += if (set.code == 0) "locksettings : verrouillage désactivé"
        else "locksettings : échec ${set.out.trim().take(120)}"

        Shell.root("settings put secure lockscreen.disabled 1")
        Shell.root("settings put secure lock_screen_lock_after_timeout 0")
        Shell.root("settings put system screen_off_timeout 2147483647")
        Shell.root("svc power stayon true")
        Shell.root("wm dismiss-keyguard")
        done += "délai de verrouillage neutralisé, écran maintenu allumé"

        remember(ctx, true)
        return done
    }

    /** Rétablit un comportement normal. */
    fun on(ctx: Context): List<String> {
        val done = mutableListOf<String>()
        val dpm = ctx.getSystemService(DevicePolicyManager::class.java)
        val admin = ComponentName(ctx, AdminReceiver::class.java)
        if (dpm.isDeviceOwnerApp(ctx.packageName)) {
            runCatching { dpm.setKeyguardDisabled(admin, false) }
        }
        Shell.root("locksettings set-disabled false")
        Shell.root("settings put secure lockscreen.disabled 0")
        Shell.root("settings put secure lock_screen_lock_after_timeout 5000")
        Shell.root("settings put system screen_off_timeout 60000")
        Shell.root("svc power stayon usb")
        done += "verrouillage réactivé"
        remember(ctx, false)
        return done
    }

    /** Réapplique si l'utilisateur ou une mise à jour a remis le verrouillage. */
    fun enforce(ctx: Context) {
        if (!wanted(ctx)) return
        val state = Shell.root("locksettings get-disabled").out.trim()
        if (state != "true") {
            Log.w("verrouillage réapparu, réapplication")
            off(ctx, null)
        }
        Shell.root("svc power stayon true")
        Shell.root("settings put system screen_off_timeout 2147483647")
    }

    fun status(): Map<String, String> = mapOf(
        "disabled" to Shell.root("locksettings get-disabled").out.trim(),
        "lock_after" to Shell.root("settings get secure lock_screen_lock_after_timeout").out.trim(),
        "screen_off" to Shell.root("settings get system screen_off_timeout").out.trim(),
        "stayon" to Shell.root("settings get global stay_on_while_plugged_in").out.trim(),
        "sdk" to Build.VERSION.SDK_INT.toString()
    )
}
