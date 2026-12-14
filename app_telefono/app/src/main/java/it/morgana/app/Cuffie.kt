package it.morgana.app

import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build

/**
 * Le cuffie collegate (con il filo, USB o Bluetooth). Con le cuffie la voce di Morgana non torna nel microfono: nella
 * modalità voce la si può interrompere parlandole sopra. Con l'altoparlante no (si sentirebbe da sola).
 */
object Cuffie {
    private val tipi = buildSet {
        add(AudioDeviceInfo.TYPE_WIRED_HEADSET)
        add(AudioDeviceInfo.TYPE_WIRED_HEADPHONES)
        add(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP)
        add(AudioDeviceInfo.TYPE_BLUETOOTH_SCO)
        add(AudioDeviceInfo.TYPE_USB_HEADSET)
        if (Build.VERSION.SDK_INT >= 31) add(AudioDeviceInfo.TYPE_BLE_HEADSET)
    }

    fun collegate(c: Context): Boolean = try {
        (c.getSystemService(Context.AUDIO_SERVICE) as AudioManager)
            .getDevices(AudioManager.GET_DEVICES_OUTPUTS).any { it.type in tipi }
    } catch (e: Exception) {
        false
    }
}
