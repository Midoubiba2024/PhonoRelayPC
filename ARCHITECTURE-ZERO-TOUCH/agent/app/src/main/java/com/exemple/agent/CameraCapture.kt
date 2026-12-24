package com.exemple.agent

import android.content.Context
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.os.Handler
import android.os.HandlerThread
import android.view.Surface

/**
 * Capture caméra, branchée sur la même surface d'encodeur que l'écran.
 * Démarrage exclusif : on coupe l'écran avant d'ouvrir la caméra.
 */
class CameraCapture(private val ctx: Context) {

    private var thread: HandlerThread? = null
    private var handler: Handler? = null
    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null

    fun start(surface: Surface, width: Int, height: Int) {
        stop()
        val t = HandlerThread("camera").apply { start() }
        thread = t
        val h = Handler(t.looper)
        handler = h

        val cm = ctx.getSystemService(CameraManager::class.java)
        val id = pickCamera(cm) ?: throw IllegalStateException("aucune caméra")

        @Suppress("MissingPermission")
        cm.openCamera(id, object : CameraDevice.StateCallback() {
            override fun onOpened(dev: CameraDevice) {
                device = dev
                val req = dev.createCaptureRequest(CameraDevice.TEMPLATE_RECORD).apply {
                    addTarget(surface)
                    set(CaptureRequest.CONTROL_MODE, CaptureRequest.CONTROL_MODE_AUTO)
                }
                @Suppress("DEPRECATION")
                dev.createCaptureSession(listOf(surface), object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(s: CameraCaptureSession) {
                        session = s
                        runCatching { s.setRepeatingRequest(req.build(), null, h) }
                            .onFailure { Log.e("requête caméra", it) }
                    }

                    override fun onConfigureFailed(s: CameraCaptureSession) {
                        Log.e("session caméra refusée")
                    }
                }, h)
            }

            override fun onDisconnected(dev: CameraDevice) {
                Log.w("caméra déconnectée"); dev.close(); device = null
            }

            override fun onError(dev: CameraDevice, error: Int) {
                Log.e("caméra erreur $error"); dev.close(); device = null
            }
        }, h)
    }

    private fun pickCamera(cm: CameraManager): String? {
        val ids = cm.cameraIdList
        return ids.firstOrNull { id ->
            val ch = cm.getCameraCharacteristics(id)
            ch.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
        } ?: ids.firstOrNull()
    }

    fun stop() {
        runCatching { session?.close() }; session = null
        runCatching { device?.close() }; device = null
        thread?.quitSafely(); thread = null
        handler = null
    }
}
