"""Terminal grafik motoru testleri."""

from src.charts.terminal_charts import (
    format_compact_number,
    render_horizontal_bar_chart,
    render_line_chart,
    render_sparkline,
)


def test_compact_number_formatting():
    assert format_compact_number(1_500_000_000) == "1.50B"
    assert format_compact_number(25_000_000) == "25.00M"
    assert format_compact_number(4_200) == "4.2K"


def test_line_chart_renders_points_and_axes():
    chart = render_line_chart([10.0, 12.0, 11.5, 14.0, 15.0], title="Test Fiyat")
    assert "Test Fiyat" in chart
    assert "●" in chart
    assert "└" in chart


def test_horizontal_bar_chart_and_sparkline():
    bar = render_horizontal_bar_chart(
        ["2023", "2024"], [1_000_000_000, 2_000_000_000], title="Ciro"
    )
    assert "Ciro" in bar
    assert "█" in bar
    assert "2.00B" in bar

    spark = render_sparkline([100, 200, 400, 300, 500], title="Hacim")
    assert "Hacim" in spark
    assert "█" in spark
