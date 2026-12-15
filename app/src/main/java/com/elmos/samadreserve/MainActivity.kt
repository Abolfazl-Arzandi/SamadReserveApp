package com.elmos.samadreserve

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.widget.ArrayAdapter
import android.widget.AutoCompleteTextView
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.switchmaterial.SwitchMaterial
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch
import java.text.NumberFormat
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var tvWalletBalance: TextView
    private lateinit var tvAccountInfo: TextView
    private lateinit var tvServiceState: TextView
    private lateinit var tvNextCheck: TextView
    private lateinit var tvServerBanner: TextView
    private lateinit var llDaysContainer: LinearLayout
    private lateinit var tvLogs: TextView
    private lateinit var svLogs: ScrollView
    private lateinit var switchAuto: SwitchMaterial
    private lateinit var actSelf: AutoCompleteTextView
    private lateinit var btnCheckNow: MaterialButton
    private lateinit var btnAccount: FrameLayout
    private lateinit var btnClearLogs: MaterialButton
    private lateinit var controlCard: MaterialCardView

    private var currentSelfList: List<SelfOption> = emptyList()

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* Continue regardless */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        tvWalletBalance = findViewById(R.id.tvWalletBalance)
        tvAccountInfo = findViewById(R.id.tvAccountInfo)
        tvServiceState = findViewById(R.id.tvServiceState)
        tvNextCheck = findViewById(R.id.tvNextCheck)
        tvServerBanner = findViewById(R.id.tvServerBanner)
        llDaysContainer = findViewById(R.id.llDaysContainer)
        tvLogs = findViewById(R.id.tvLogs)
        svLogs = findViewById(R.id.svLogs)
        switchAuto = findViewById(R.id.switchAuto)
        actSelf = findViewById(R.id.actSelf)
        btnCheckNow = findViewById(R.id.btnCheckNow)
        btnAccount = findViewById(R.id.btnAccount)
        btnClearLogs = findViewById(R.id.btnClearLogs)
        controlCard = findViewById(R.id.controlCard)

        requestNotificationPermissionIfNeeded()

        val cachedSelfs = AppStateHolder.loadCachedSelfs(this)
        AppStateHolder.state.value = AppStateHolder.state.value.copy(selfOptions = cachedSelfs)
        updateSelfDropdown(cachedSelfs)
        refreshAccountHeader(AppStateHolder.state.value.credit)

        if (!hasCredentials()) {
            showLoginDialog(cancelable = false)
        }

        btnAccount.setOnClickListener { showLoginDialog(cancelable = true) }
        btnClearLogs.setOnClickListener { AppStateHolder.clearLogs() }

        actSelf.setOnItemClickListener { _, _, position, _ ->
            val picked = currentSelfList.getOrNull(position) ?: return@setOnItemClickListener
            getSharedPreferences("samad_prefs", Context.MODE_PRIVATE)
                .edit()
                .putString("self_id", picked.id)
                .apply()
            AppStateHolder.appendLog("Dining hall changed to ID ${picked.id}")
        }

        switchAuto.setOnClickListener {
            if (!hasCredentials()) {
                switchAuto.isChecked = false
                showLoginDialog(cancelable = false)
                return@setOnClickListener
            }
            val intent = Intent(this, ReserveService::class.java)
            if (AppStateHolder.state.value.isRunning) {
                intent.action = ReserveService.ACTION_STOP
                startService(intent)
            } else {
                intent.action = ReserveService.ACTION_START
                ContextCompat.startForegroundService(this, intent)
            }
        }

        btnCheckNow.setOnClickListener {
            if (!hasCredentials()) {
                showLoginDialog(cancelable = false)
                return@setOnClickListener
            }
            val intent = Intent(this, ReserveService::class.java).apply {
                action = ReserveService.ACTION_CHECK_NOW
            }
            ContextCompat.startForegroundService(this, intent)
        }

        lifecycleScope.launch {
            AppStateHolder.state.collect { st ->
                renderUiState(st)
            }
        }
    }

    private fun requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }

    private fun hasCredentials(): Boolean {
        val prefs = getSharedPreferences("samad_prefs", Context.MODE_PRIVATE)
        val u = prefs.getString("username", "") ?: ""
        val p = prefs.getString("password", "") ?: ""
        return u.isNotBlank() && p.isNotBlank()
    }

    private fun refreshAccountHeader(credit: Long?) {
        val prefs = getSharedPreferences("samad_prefs", Context.MODE_PRIVATE)
        val u = prefs.getString("username", "")?.ifBlank { "NOT SET" } ?: "NOT SET"
        tvAccountInfo.text = "ID: $u"
        tvWalletBalance.text = if (credit != null) {
            "${NumberFormat.getNumberInstance(Locale.US).format(credit)} IRR"
        } else {
            "— IRR"
        }
    }

    private fun updateSelfDropdown(options: List<SelfOption>) {
        if (options.isEmpty() || options == currentSelfList) return
        currentSelfList = options
        val adapter = ArrayAdapter(this, android.R.layout.simple_dropdown_item_1line, options)
        actSelf.setAdapter(adapter)

        val savedId = getSharedPreferences("samad_prefs", Context.MODE_PRIVATE)
            .getString("self_id", "29") ?: "29"
        val selected = options.firstOrNull { it.id == savedId } ?: options.first()
        actSelf.setText(selected.name, false)
    }

    private fun showLoginDialog(cancelable: Boolean) {
        val view = LayoutInflater.from(this).inflate(R.layout.dialog_login, null)
        val etUser = view.findViewById<TextInputEditText>(R.id.etUsername)
        val etPass = view.findViewById<TextInputEditText>(R.id.etPassword)

        val prefs = getSharedPreferences("samad_prefs", Context.MODE_PRIVATE)
        etUser.setText(prefs.getString("username", ""))
        etPass.setText(prefs.getString("password", ""))

        val dialog = AlertDialog.Builder(this)
            .setView(view)
            .setCancelable(cancelable)
            .setPositiveButton("SAVE", null)
            .apply {
                if (cancelable) setNegativeButton("CANCEL", null)
            }
            .create()

        dialog.setOnShowListener {
            dialog.window?.setBackgroundDrawable(
                GradientDrawable().apply {
                    cornerRadius = 28f * resources.displayMetrics.density
                    setColor(Color.WHITE)
                }
            )
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val u = etUser.text?.toString()?.trim() ?: ""
                val p = etPass.text?.toString()?.trim() ?: ""
                if (u.isEmpty() || p.isEmpty()) {
                    etUser.error = if (u.isEmpty()) "Required" else null
                    etPass.error = if (p.isEmpty()) "Required" else null
                    return@setOnClickListener
                }
                prefs.edit()
                    .putString("username", u)
                    .putString("password", p)
                    .apply()
                refreshAccountHeader(AppStateHolder.state.value.credit)
                AppStateHolder.appendLog("Account saved: $u")
                dialog.dismiss()
            }
        }
        dialog.show()
    }

    private fun roundedBg(color: Int, radiusDp: Float, strokeColor: Int? = null, strokeDp: Float = 0f): GradientDrawable {
        val d = resources.displayMetrics.density
        return GradientDrawable().apply {
            cornerRadius = radiusDp * d
            setColor(color)
            if (strokeColor != null) setStroke((strokeDp * d).toInt().coerceAtLeast(1), strokeColor)
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    private fun renderUiState(st: UiState) {
        refreshAccountHeader(st.credit)
        updateSelfDropdown(st.selfOptions)

        tvServiceState.text = st.statusText
        tvNextCheck.text = st.nextCheckText
        if (switchAuto.isChecked != st.isRunning) {
            switchAuto.isChecked = st.isRunning
        }
        controlCard.alpha = if (st.statusText.equals("CHECKING", ignoreCase = true) ||
            st.statusText.startsWith("CHECKING", ignoreCase = true)
        ) 0.86f else 1f

        tvServerBanner.text = st.serverMessage
        when (st.bannerStatus) {
            "success" -> {
                tvServerBanner.background = roundedBg(Color.parseColor("#0B0B0B"), 16f)
                tvServerBanner.setTextColor(Color.WHITE)
            }
            "error" -> {
                tvServerBanner.background = roundedBg(Color.WHITE, 16f, Color.parseColor("#0B0B0B"), 1.5f)
                tvServerBanner.setTextColor(Color.parseColor("#0B0B0B"))
            }
            else -> {
                tvServerBanner.background = roundedBg(Color.parseColor("#F1F1F1"), 16f)
                tvServerBanner.setTextColor(Color.parseColor("#6E6E6E"))
            }
        }

        llDaysContainer.removeAllViews()
        if (st.days.isEmpty()) {
            val tv = TextView(this).apply {
                text = "No schedule loaded yet."
                setTextColor(Color.parseColor("#6E6E6E"))
                textSize = 12.5f
                setPadding(dp(4), dp(10), dp(4), dp(4))
            }
            llDaysContainer.addView(tv)
        } else {
            for (day in st.days) {
                llDaysContainer.addView(buildDayRow(day))
            }
        }

        tvLogs.text = st.logs.joinToString("\n")
        svLogs.post { svLogs.fullScroll(View.FOCUS_DOWN) }
    }

    private fun buildDayRow(day: DayStatus): View {
        val row = LayoutInflater.from(this).inflate(R.layout.item_day_row, llDaysContainer, false)
        val flIcon = row.findViewById<FrameLayout>(R.id.flDayIcon)
        val ivIcon = row.findViewById<ImageView>(R.id.ivDayIcon)
        val tvName = row.findViewById<TextView>(R.id.tvDayName)
        val tvDetail = row.findViewById<TextView>(R.id.tvDayDetail)
        val tvBadge = row.findViewById<TextView>(R.id.tvDayBadge)

        tvName.text = "${day.dayName.uppercase(Locale.US)}  •  ${day.jalaliDate}"
        tvDetail.text = day.detail

        val ink = Color.parseColor("#0B0B0B")
        val white = Color.WHITE
        val muted = Color.parseColor("#6E6E6E")
        val fill = Color.parseColor("#F1F1F1")

        when (day.status) {
            "OK" -> {
                flIcon.setBackgroundResource(R.drawable.bg_bubble_dark)
                ivIcon.setImageResource(R.drawable.ic_check)
                ivIcon.imageTintList = ColorStateList.valueOf(white)
                tvBadge.text = "RESERVED"
                tvBadge.background = roundedBg(ink, 12f)
                tvBadge.setTextColor(white)
            }
            "FAILED" -> {
                flIcon.setBackgroundResource(R.drawable.bg_bubble_dark)
                ivIcon.setImageResource(R.drawable.ic_close)
                ivIcon.imageTintList = ColorStateList.valueOf(white)
                tvBadge.text = "FULL"
                tvBadge.background = roundedBg(Color.parseColor("#1F1F1F"), 12f)
                tvBadge.setTextColor(white)
            }
            "OPEN" -> {
                flIcon.setBackgroundResource(R.drawable.bg_bubble_light)
                ivIcon.setImageResource(R.drawable.ic_dot)
                ivIcon.imageTintList = ColorStateList.valueOf(ink)
                tvBadge.text = "OPEN"
                tvBadge.background = roundedBg(white, 12f, ink, 1.2f)
                tvBadge.setTextColor(ink)
            }
            "SKIPPED" -> {
                flIcon.setBackgroundResource(R.drawable.bg_bubble_light)
                ivIcon.setImageResource(R.drawable.ic_minus)
                ivIcon.imageTintList = ColorStateList.valueOf(muted)
                tvBadge.text = "SKIPPED"
                tvBadge.background = roundedBg(fill, 12f)
                tvBadge.setTextColor(muted)
            }
            else -> {
                flIcon.setBackgroundResource(R.drawable.bg_bubble_light)
                ivIcon.setImageResource(R.drawable.ic_minus)
                ivIcon.imageTintList = ColorStateList.valueOf(Color.parseColor("#9A9A9A"))
                tvBadge.text = if (day.status == "DISABLED") "LOCKED" else "EMPTY"
                tvBadge.background = roundedBg(fill, 12f)
                tvBadge.setTextColor(muted)
            }
        }
        // Reset typeface weight so re-used rows stay bold.
        tvBadge.setTypeface(null, Typeface.BOLD)
        return row
    }
}
