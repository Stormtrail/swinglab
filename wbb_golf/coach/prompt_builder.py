"""Build structured prompts for LLM coaching from swing analysis."""

from __future__ import annotations

from .data_types import SwingAnalysis, SwingSnapshot


def build_prompt(analysis: SwingAnalysis,
                 gender: str = "male",
                 handicap: int = 15) -> str:
    """Build a coaching prompt from a completed SwingAnalysis."""
    snap = analysis.snapshot
    club = snap.club or "driver"

    lines = [
        "You are a golf teaching professional analyzing swing data from a "
        "force plate and launch monitor. Provide a brief, encouraging coaching "
        "tip (3-5 sentences) focused on the highest-priority fault. Be specific "
        "and reference the data. Do not repeat the raw numbers — interpret them.",
        "",
        f"## Golfer Profile",
        f"- Handicap: {handicap}",
        f"- Gender: {gender}",
        f"- Club: {club}",
        "",
    ]

    # Swing data section
    lines.append("## Swing Data")
    if snap.peak_pct_right_backswing is not None:
        lines.append(f"- Peak trail foot loading: {snap.peak_pct_right_backswing:.0f}%")
    if snap.pct_left_at_impact is not None:
        lines.append(f"- Lead foot at impact: {snap.pct_left_at_impact:.0f}%")
    if snap.compression is not None:
        lines.append(f"- Peak ground force: {snap.compression.peak_force_ratio:.2f}x bodyweight")
    if snap.peak_cop_speed is not None:
        lines.append(f"- Peak CoP speed: {snap.peak_cop_speed:.0f} mm/s")
    if snap.transition_duration is not None:
        lines.append(f"- Transition duration: {snap.transition_duration:.3f}s")
    if snap.downswing_duration is not None:
        lines.append(f"- Downswing duration: {snap.downswing_duration:.3f}s")

    # Launch monitor data
    if snap.club_speed is not None:
        lines.append(f"- Club speed: {snap.club_speed} mph")
    if snap.ball_speed is not None:
        lines.append(f"- Ball speed: {snap.ball_speed} mph")
    if snap.ball_vla is not None:
        lines.append(f"- Launch angle: {snap.ball_vla} degrees")
    if snap.ball_spin is not None:
        lines.append(f"- Spin rate: {snap.ball_spin} rpm")
    if snap.smash_factor is not None:
        lines.append(f"- Smash factor: {snap.smash_factor}")

    # Pose data
    if snap.spine_angle_at_address is not None and snap.spine_angle_at_impact is not None:
        change = snap.spine_angle_at_address - snap.spine_angle_at_impact
        lines.append(f"- Spine angle change (address to impact): {change:.1f} degrees")
    if snap.peak_x_factor is not None:
        lines.append(f"- Peak X-factor: {snap.peak_x_factor:.1f} degrees")

    lines.append("")

    # Detected faults
    if analysis.faults:
        lines.append("## Detected Faults (highest severity first)")
        for fault in analysis.faults:
            sev_label = "HIGH" if fault.severity >= 0.7 else "MEDIUM" if fault.severity >= 0.4 else "LOW"
            lines.append(f"- **{fault.name}** ({sev_label}): {fault.description}")
        lines.append("")

    # Benchmark comparisons
    if analysis.comparisons:
        lines.append("## Benchmark Comparisons")
        for comp in analysis.comparisons:
            if comp.value is not None:
                lines.append(
                    f"- {comp.label}: {comp.value:.1f} "
                    f"(benchmark: {comp.benchmark_mean:.1f}, "
                    f"rating: {comp.rating})"
                )
        lines.append("")

    if analysis.overall_score is not None:
        lines.append(f"## Overall Score: {analysis.overall_score:.0f}/100")
        lines.append("")

    lines.append(
        "Provide your coaching tip now. Focus on the most impactful change "
        "they can make. Include a specific drill or feel they can try."
    )

    return "\n".join(lines)
