package com.exemple.agent

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.os.Bundle
import android.widget.Toast

/**
 * Écran d'appoint, utile une seule fois.
 *
 * En fonctionnement nominal l'agent tourne sans interface. Cette activité sert à
 * démarrer le service à la main et, si `appops PROJECT_MEDIA allow` n'a pas été
 * posé, à recueillir le consentement de capture une fois.
 */
class MainActivity : Activity() {

    private val notifPerm = 1
    private val projectionPerm = 2

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), notifPerm)
        }
        startAgent()
        Toast.makeText(this, "agent démarré", Toast.LENGTH_SHORT).show()
        askProjectionIfNeeded()
    }

    private fun startAgent() {
        runCatching {
            startForegroundService(
                Intent(this, AgentService::class.java).setAction(AgentService.ACTION_START)
            )
        }.onFailure { Log.w("démarrage manuel impossible", it) }
    }

    /** Sans l'appops, le système exigera un consentement : on le capte ici. */
    private fun askProjectionIfNeeded() {
        if (ScreenCapture.hasCachedConsent(this)) return
        val mpm = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        runCatching { startActivityForResult(mpm.createScreenCaptureIntent(), projectionPerm) }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == projectionPerm && resultCode == RESULT_OK && data != null) {
            ScreenCapture.storeConsent(this, data)
            Log.i("consentement de capture mémorisé")
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int, permissions: Array<out String>, grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        Log.i("permissions: $requestCode")
    }
}
