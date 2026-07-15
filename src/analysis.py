"""Métricas, simulación y gráficos del experimento."""

from .acoustic_fdm_fsk import (
    compute_error_metrics,
    plot_energy_margins,
    plot_error_histograms,
    plot_source_and_reconstruction,
    plot_source_color_histograms,
    plot_spectrogram,
    run_simulated_repetitions,
    save_metrics_csv,
    save_summary_json,
    simulated_acoustic_channel,
    summarize_metrics,
    write_run_artifacts,
)

__all__ = [
    "compute_error_metrics",
    "plot_energy_margins",
    "plot_error_histograms",
    "plot_source_and_reconstruction",
    "plot_source_color_histograms",
    "plot_spectrogram",
    "run_simulated_repetitions",
    "save_metrics_csv",
    "save_summary_json",
    "simulated_acoustic_channel",
    "summarize_metrics",
    "write_run_artifacts",
]
