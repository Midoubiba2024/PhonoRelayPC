package com.exemple.agent

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context

class AgentApp : Application() {

    override fun onCreate() {
        super.onCreate()
        val nm = getSystemService(NotificationManager::class.java)
        // Canal sans son et de faible importance : la notification reste discrète.
        val ch = NotificationChannel(
            CHANNEL,
            getString(R.string.channel_service),
            NotificationManager.IMPORTANCE_LOW
        ).apply {
            setShowBadge(false)
            enableVibration(false)
            setSound(null, null)
            lockscreenVisibility = android.app.Notification.VISIBILITY_SECRET
        }
        nm.createNotificationChannel(ch)
        instance = this
    }

    companion object {
        const val CHANNEL = "agent"
        lateinit var instance: AgentApp
            private set

        fun ctx(): Context = instance
    }
}
