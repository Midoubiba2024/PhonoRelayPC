package com.exemple.agent

import android.app.Notification
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.util.Base64
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.File

/**
 * Service central. Démarre en `dataSync` (droit au démarrage depuis le boot),
 * puis ajoute les types camera et mediaProjection à la demande.
 */
class AgentService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var net: NetClient? = null
    private var encoder: H264Encoder? = null
    private var camera: CameraCapture? = null
    private var wake: PowerManager.WakeLock? = null
    private var heartbeat: Job? = null
    private var streaming = false
    private var source: String? = null
    @Volatile private var closing = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        startForegroundCompat(ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        wake = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "agent:net")
            .apply { setReferenceCounted(false); acquire() }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> { stop(); stopSelf(); return START_NOT_STICKY }
            else -> if (net == null) begin()
        }
        return START_STICKY
    }

    private fun begin() {
        val url = configUrl()
        if (url.isNullOrBlank()) {
            Log.w("aucune URL d'agent configurée (files/agent.conf)")
            return
        }
        net = NetClient(this, ::handle, ::state).also { it.connect(url) }
        // réapplication du verrouillage désactivé, au démarrage puis toutes les 5 min
        scope.launch {
            Lock.enforce(this@AgentService)
            while (!closing) {
                delay(300_000)
                runCatching { Lock.enforce(this@AgentService) }
            }
        }
        heartbeat = scope.launch {
            while (!closing) {
                delay(30_000)
                send(JSONObject().put("t", "hb").put("up", uptimeSeconds()))
            }
        }
    }

    private fun prefs() = getSharedPreferences("agent", Context.MODE_PRIVATE)

    /**
     * URL dans les préférences, sinon files/agent.conf.
     * Un jeton éventuel (`token=`) et l'identité de l'appareil sont ajoutés en
     * paramètres : c'est le mode sans certificat, pour un usage à un opérateur.
     */
    private fun configUrl(): String? {
        val f = File(filesDir, "agent.conf")
        val lines = if (f.exists()) f.readLines() else emptyList()
        fun value(key: String) = lines
            .firstOrNull { it.trim().startsWith("$key=") }
            ?.substringAfter("=")?.trim()?.takeIf { it.isNotBlank() }

        val base = prefs().getString(KEY_URL, null)?.takeIf { it.isNotBlank() }
            ?: value("url") ?: return null
        val token = value("token") ?: return base
        val id = value("id") ?: prefs().getString("id", null) ?: android.os.Build.MODEL
        val sep = if (base.contains('?')) '&' else '?'
        return "$base$sep" + "t=" + java.net.URLEncoder.encode(token, "UTF-8") +
            "&role=agent&id=" + java.net.URLEncoder.encode(id, "UTF-8")
    }

    private fun uptimeSeconds() =
        android.os.SystemClock.elapsedRealtime() / 1000

    private fun state(s: String) = Log.i("état: $s")

    private fun handle(text: String) {
        val obj = runCatching { JSONObject(text) }.getOrNull() ?: return
        val id = obj.optString("id")
        val cmd = obj.optString("cmd")
        if (cmd.isEmpty()) return // signaux du relais (session.start, session.end)
        val a = obj.optJSONObject("a") ?: JSONObject()
        Log.i("cmd $cmd")

        scope.launch {
            val res = JSONObject().apply { put("id", id); put("t", "res") }
            try {
                when (cmd) {
                    "ping" -> res.put("ok", true)
                    "info" -> res.put("ok", true).put("data", info())
                    "shell" -> {
                        val r = Shell.root(a.optString("cmd"))
                        res.put("ok", r.code == 0).put("code", r.code).put("out", r.out.take(65_536))
                    }
                    "tap" -> res.put("ok", Shell.tap(a.getInt("x"), a.getInt("y")).code == 0)
                    "swipe" -> res.put("ok", Shell.swipe(
                        a.getInt("x1"), a.getInt("y1"), a.getInt("x2"), a.getInt("y2"),
                        a.optInt("ms", 250)
                    ).code == 0)
                    "text" -> res.put("ok", Shell.text(a.optString("s")).code == 0)
                    "key" -> res.put("ok", Shell.key(a.getInt("code")).code == 0)
                    "wake" -> { Shell.wake(this@AgentService); res.put("ok", true) }
                    "sleep" -> { Shell.sleep(); res.put("ok", true) }
                    "lock" -> { Shell.lock(this@AgentService); res.put("ok", true) }
                    "lock.off" -> res.put("ok", true).put("data", Lock.off(this@AgentService, a.optString("old")))
                    "lock.on" -> res.put("ok", true).put("data", Lock.on(this@AgentService))
                    "lock.status" -> res.put("ok", true).put("data", org.json.JSONObject(Lock.status()))
                    "cap" -> res.put("ok", true).put("data", screenshot())
                    "video.start" -> res.put("ok", true).put("data", videoStart(a))
                    "video.stop" -> { videoStop(); res.put("ok", true) }
                    "keyframe" -> { encoder?.requestKeyFrame(); res.put("ok", true) }
                    else -> res.put("ok", false).put("e", "commande inconnue")
                }
            } catch (t: Throwable) {
                Log.e("échec $cmd", t)
                res.put("ok", false).put("e", t.message ?: t.javaClass.simpleName)
            }
            send(res)
        }
    }

    private fun send(o: JSONObject) {
        net?.send(o.toString())
    }

    private fun info(): JSONObject = JSONObject()
        .put("model", Build.MODEL)
        .put("sdk", Build.VERSION.SDK_INT)
        .put("fingerprint", Build.FINGERPRINT)
        .put("streaming", streaming)
        .put("source", source ?: "aucune")
        .put("uptime", uptimeSeconds())
        .put("battery", battery())

    private fun battery(): Int = runCatching {
        (registerReceiver(null, android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            ?.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL, -1)) ?: -1
    }.getOrDefault(-1)

    private fun screenshot(): String {
        val f = File(cacheDir, "shot.png")
        val r = Shell.root("screencap -p ${f.absolutePath}")
        if (r.code != 0 || !f.exists()) throw IllegalStateException("capture impossible")
        val bytes = f.readBytes()
        f.delete()
        return Base64.encodeToString(bytes, Base64.NO_WRAP)
    }

    private fun videoStart(a: JSONObject): JSONObject {
        videoStop()
        val want = a.optString("source", "screen")
        val (w, h) = ScreenCapture.scaledSize(this, a.optInt("max", 960))
        val fps = a.optInt("fps", 30).coerceIn(5, 60)
        val bitrate = a.optInt("bitrate", 2_500_000)

        val enc = H264Encoder(w, h, bitrate, fps) { data, key ->
            if (streaming && net?.connected == true) {
                net?.send(JSONObject().put("t", "video.meta").put("key", key).toString())
                net?.sendBinary(data)
            }
        }
        encoder = enc
        enc.start()

        when (want) {
            "camera" -> {
                startForegroundCompat(TYPES_CAMERA)
                camera = CameraCapture(this)
                camera?.start(enc.inputSurface, w, h)
            }
            else -> {
                // le type mediaProjection doit être déclaré après l'obtention
                ScreenCapture.start(this, enc.inputSurface, w, h, ScreenCapture.dpi(this))
                startForegroundCompat(TYPES_PROJECTION)
            }
        }
        source = want
        streaming = true
        Log.i("flux $want ${w}x$h@$fps")
        return JSONObject().put("w", w).put("h", h).put("fps", fps)
    }

    private fun videoStop() {
        streaming = false
        runCatching { camera?.stop() }; camera = null
        runCatching { ScreenCapture.stop() }
        runCatching { encoder?.stop() }; encoder = null
        source = null
        startForegroundCompat(ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
    }

    private fun startForegroundCompat(type: Int) {
        val pi = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val n: Notification = Notification.Builder(this, AgentApp.CHANNEL)
            .setContentTitle(getString(R.string.app_name))
            .setContentText("service actif")
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setOngoing(true)
            .setContentIntent(pi)
            .build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(NOTIF_ID, n, type)
        else startForeground(NOTIF_ID, n)
    }

    private fun stop() {
        closing = true
        videoStop()
        heartbeat?.cancel()
        net?.close(); net = null
        wake?.let { if (it.isHeld) it.release() }
        scope.cancel()
    }

    override fun onDestroy() {
        closing = true
        runCatching { videoStop() }
        runCatching { net?.close() }
        runCatching { wake?.takeIf { it.isHeld }?.release() }
        runCatching { scope.cancel() }
        super.onDestroy()
    }

    companion object {
        const val ACTION_START = "com.exemple.agent.START"
        const val ACTION_STOP = "com.exemple.agent.STOP"
        const val KEY_URL = "url"
        private const val NOTIF_ID = 41

        private val TYPES_CAMERA =
            ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC or ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA
        private val TYPES_PROJECTION =
            ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC or ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
    }
}
