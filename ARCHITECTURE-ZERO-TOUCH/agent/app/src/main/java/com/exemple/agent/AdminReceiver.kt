package com.exemple.agent

import android.app.admin.DeviceAdminReceiver
import android.content.Context
import android.content.Intent

/**
 * Récepteur d'administration. Sert au statut Device Owner posé par le
 * provisionnement (`dpm set-device-owner com.exemple.agent/.AdminReceiver`) :
 * permissions accordées d'office, masquage de l'appli, réglages verrouillés.
 */
class AdminReceiver : DeviceAdminReceiver() {
    override fun onEnabled(context: Context, intent: Intent) {
        Log.i("admin activé")
    }
}
