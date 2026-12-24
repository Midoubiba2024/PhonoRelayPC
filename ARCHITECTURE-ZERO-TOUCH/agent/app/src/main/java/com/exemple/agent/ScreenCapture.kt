package com.exemple.agent

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.view.Surface

/**
 * Capture d'écran par MediaProjection.
 *
 * Le consentement est le seul point qui pourrait demander une main humaine. Trois
 * étages, du plus silencieux au plus coûteux :
 *   1. appops PROJECT_MEDIA = allow  -> getMediaProjection() sans aucune boîte ;
 *   2. consentement mémorisé par MainActivity (repli) ;
 *   3. échec : le service signale `need_consent` au client.
 */
object ScreenCapture {

    private const val PREFS = "agent"
    private const val KEY_OK = "consent_result"
    private const val KEY_INTENT = "consent_intent"

    private var projection: MediaProjection? = null
    private var display: VirtualDisplay? = null

    fun hasCachedConsent(ctx: Context): Boolean =
        prefs(ctx).getBoolean(KEY_OK, false)

    fun storeConsent(ctx: Context, data: Intent) {
        prefs(ctx).edit()
            .putBoolean(KEY_OK, true)
            .putString(KEY_INTENT, data.toUri(Intent.URI_INTENT_SCHEME))
            .apply()
    }

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun manager(ctx: Context) =
        ctx.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager

    fun start(ctx: Context, surface: Surface, width: Int, height: Int, dpi: Int): MediaProjection {
        stop()
        val mpm = manager(ctx)

        val mp = firstNonNull(
            // 1. silencieux quand l'appops est posé
            { mpm.getMediaProjection(Activity.RESULT_OK, mpm.createScreenCaptureIntent()) },
            // 2. consentement mémorisé
            {
                val raw = prefs(ctx).getString(KEY_INTENT, null)
                    ?: throw IllegalStateException("no_consent")
                val intent = Intent.parseUri(raw, Intent.URI_INTENT_SCHEME)
                mpm.getMediaProjection(Activity.RESULT_OK, intent)
            }
        )

        mp.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() {
                Log.w("projection arrêtée par le système")
                stop()
            }
        }, null)

        display = mp.createVirtualDisplay(
            "agent", width, height, dpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            surface, null, null
        )
        projection = mp
        return mp
    }

    private fun firstNonNull(vararg steps: () -> MediaProjection): MediaProjection {
        var last: Throwable? = null
        for (step in steps) {
            try {
                return step()
            } catch (t: Throwable) {
                last = t
            }
        }
        throw (last ?: IllegalStateException("projection impossible"))
    }

    fun stop() {
        runCatching { display?.release() }
        display = null
        runCatching { projection?.stop() }
        projection = null
    }

    /** Dimensions d'encodage, arrondies à des multiples de 16 et bornées. */
    fun scaledSize(ctx: Context, maxSize: Int): Pair<Int, Int> {
        val m = ctx.resources.displayMetrics
        val w = m.widthPixels
        val h = m.heightPixels
        val scale = if (maxOf(w, h) > maxSize) maxSize.toFloat() / maxOf(w, h) else 1f
        fun even(v: Int) = ((v * scale).toInt() / 16) * 16
        return even(w).coerceAtLeast(320) to even(h).coerceAtLeast(320)
    }

    fun dpi(ctx: Context): Int = ctx.resources.displayMetrics.densityDpi
}
