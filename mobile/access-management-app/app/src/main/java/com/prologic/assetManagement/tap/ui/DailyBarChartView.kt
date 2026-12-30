package com.prologic.assetManagement.tap.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.RectF
import android.util.AttributeSet
import android.util.TypedValue
import android.view.View
import kotlin.math.max
import kotlin.math.min

/**
 * A small bar chart of litres per day, drawn on a Canvas (the app has no chart library).
 * Bars are Okabe-Ito blue. A day whose data is not complete gets a lighter, hatched bar, and the
 * legend under the chart explains the hatching, so the difference does not rest on colour.
 * The scaling is done by [buildChartModel]; this view only draws.
 */
class DailyBarChartView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private var model: ChartModel? = null
    private var maxLabel: String = ""
    private var legendText: String = ""
    private var emptyText: String = ""

    private fun dp(value: Float) =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, resources.displayMetrics)

    private fun sp(value: Float) =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, value, resources.displayMetrics)

    private val barPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = OkabeIto.BLUE
    }
    private val lightBarPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = OkabeIto.BLUE
        alpha = 70
    }
    private val outlinePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = OkabeIto.BLUE
        strokeWidth = dp(1f)
    }
    private val hatchPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = OkabeIto.BLUE
        strokeWidth = dp(1.5f)
    }
    private val axisPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = 0xFF9EA0A0.toInt()
        strokeWidth = dp(1f)
    }
    private val maxLinePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        color = 0xFF9EA0A0.toInt()
        strokeWidth = dp(1f)
        pathEffect = DashPathEffect(floatArrayOf(dp(4f), dp(3f)), 0f)
    }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xFF707273.toInt()
        textSize = sp(11f)
    }

    private val rect = RectF()

    /**
     * Shows [chart]. [maxLabel] is drawn at the top line ("Max 1,234 L"), [legendText] next to a
     * hatched swatch, [emptyText] when there is no data at all.
     */
    fun setChart(chart: ChartModel?, maxLabel: String, legendText: String, emptyText: String) {
        this.model = chart
        this.maxLabel = maxLabel
        this.legendText = legendText
        this.emptyText = emptyText
        requestLayout()
        invalidate()
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        val width = MeasureSpec.getSize(widthMeasureSpec)
        val desired = dp(200f).toInt() + paddingTop + paddingBottom
        setMeasuredDimension(width, resolveSize(desired, heightMeasureSpec))
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val chart = model
        val left = paddingLeft.toFloat()
        val right = (width - paddingRight).toFloat()
        val top = paddingTop.toFloat()
        val bottom = (height - paddingBottom).toFloat()
        val lineHeight = textPaint.fontSpacing
        if (chart == null || !chart.hasData) {
            val textWidth = textPaint.measureText(emptyText)
            canvas.drawText(emptyText, (left + right - textWidth) / 2f, (top + bottom) / 2f, textPaint)
            return
        }

        // From top to bottom: max label, bars, day labels, legend.
        val legendBaseline = bottom - textPaint.descent()
        val labelBaseline = legendBaseline - lineHeight - dp(4f)
        val chartBottom = labelBaseline - lineHeight
        val chartTop = top + lineHeight + dp(4f)
        val chartHeight = max(0f, chartBottom - chartTop)

        canvas.drawText(maxLabel, left, top - textPaint.ascent(), textPaint)
        canvas.drawLine(left, chartTop, right, chartTop, maxLinePaint)
        canvas.drawLine(left, chartBottom, right, chartBottom, axisPaint)

        val count = chart.bars.size
        val slot = (right - left) / count
        val barWidth = slot * 0.7f
        chart.bars.forEachIndexed { index, bar ->
            val centre = left + slot * index + slot / 2f
            if (bar.litres != null) {
                // A day with some water but a tiny share still gets a visible sliver.
                val height = if (bar.litres > 0) max(dp(1.5f), chartHeight * bar.heightFraction) else 0f
                rect.set(centre - barWidth / 2f, chartBottom - height, centre + barWidth / 2f, chartBottom)
                if (bar.complete) {
                    canvas.drawRect(rect, barPaint)
                } else {
                    drawHatched(canvas, rect)
                }
            }
            bar.label?.let { label ->
                val textWidth = textPaint.measureText(label)
                val x = min(max(left, centre - textWidth / 2f), right - textWidth)
                canvas.drawText(label, x, labelBaseline, textPaint)
            }
        }

        // Legend: a hatched swatch and what it means.
        if (chart.bars.any { it.litres != null && !it.complete }) {
            val size = textPaint.textSize
            rect.set(left, legendBaseline - size + textPaint.descent() / 2f, left + size, legendBaseline + textPaint.descent() / 2f)
            drawHatched(canvas, rect)
            canvas.drawText(legendText, left + size + dp(6f), legendBaseline, textPaint)
        }
    }

    /** A lighter bar with diagonal lines and an outline. */
    private fun drawHatched(canvas: Canvas, bar: RectF) {
        canvas.drawRect(bar, lightBarPaint)
        if (bar.height() > 0f) {
            canvas.save()
            canvas.clipRect(bar)
            val step = dp(4f)
            var x = bar.left - bar.height()
            while (x < bar.right) {
                canvas.drawLine(x, bar.bottom, x + bar.height(), bar.top, hatchPaint)
                x += step
            }
            canvas.restore()
            canvas.drawRect(bar, outlinePaint)
        }
    }
}
