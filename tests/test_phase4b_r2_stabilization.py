"""Phase 4B-R.2 regression tests for core codebase stabilization and import recovery."""

import importlib
from pathlib import Path
import subprocess
import sys
import warnings

import pandas as pd
import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent

ACTIVE_SOURCE_MODULES = [
    "api",
    "src",
    "src.context",
    "src.context.builder",
    "src.context.context_builder",
    "src.context.context_features",
    "src.context.context_serializer",
    "src.context.slm_encoder",
    "src.dataset",
    "src.dataset.build_experimental_datasets",
    "src.dataset.build_final_package",
    "src.dataset.missingness",
    "src.dataset.normalization",
    "src.dataset.split",
    "src.dataset.validate_final_dataset",
    "src.dataset.windowing",
    "src.evaluation",
    "src.evaluation.metrics",
    "src.models",
    "src.preprocessing",
    "src.preprocessing.alignment",
    "src.preprocessing.build_aligned_dataset",
    "src.preprocessing.build_provenance",
    "src.preprocessing.build_windows",
    "src.preprocessing.clean_air_quality",
    "src.preprocessing.clean_meteorology",
    "src.preprocessing.clean_traffic",
    "src.preprocessing.extract_complete_traffic",
    "src.preprocessing.pipeline",
    "src.preprocessing.temporal_alignment",
    "src.preprocessing.traffic_hourly_aggregation",
    "src.preprocessing.traffic_spatial_mapping",
    "src.preprocessing.validate_alignment",
    "src.preprocessing.validate_complete_traffic",
    "src.preprocessing.validate_windows",
]


def _make_split_metadata(
    train_end: str = "2021-02-05 23:00:00",
    val_start: str = "2021-02-07 00:00:00",
    val_end: str = "2021-07-20 23:00:00",
    test_start: str = "2021-07-22 00:00:00",
) -> pd.DataFrame:
    """Construct minimal chronological split metadata matching ChronologicalSplitManager schema."""
    return pd.DataFrame(
        [
            {
                "window_id": 0,
                "station_id": 66,
                "start_timestamp": pd.Timestamp("2019-01-01 00:00:00"),
                "end_timestamp": pd.Timestamp(train_end),
                "temporal_split": "train",
            },
            {
                "window_id": 1,
                "station_id": 66,
                "start_timestamp": pd.Timestamp(val_start),
                "end_timestamp": pd.Timestamp(val_end),
                "temporal_split": "val",
            },
            {
                "window_id": 2,
                "station_id": 66,
                "start_timestamp": pd.Timestamp(test_start),
                "end_timestamp": pd.Timestamp("2021-12-31 23:00:00"),
                "temporal_split": "test",
            },
        ]
    )


def test_all_active_python_files_compile_without_syntax_warnings():
    """Verify api.py, src/, and tests/ parse and compile cleanly with zero SyntaxWarnings."""
    py_files = [PROJECT_ROOT / "api.py"]
    py_files.extend(sorted((PROJECT_ROOT / "src").rglob("*.py")))
    py_files.extend(sorted((PROJECT_ROOT / "tests").rglob("*.py")))

    assert len(py_files) >= 40
    for py_file in py_files:
        source = py_file.read_text(encoding="utf-8")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", SyntaxWarning)
            compile(source, str(py_file), "exec")
        syntax_warnings = [w for w in caught if issubclass(w.category, SyntaxWarning)]
        assert not syntax_warnings, f"{py_file} emitted SyntaxWarning: {syntax_warnings}"


@pytest.mark.parametrize("module_name", ACTIVE_SOURCE_MODULES)
def test_active_modules_import_cleanly(module_name: str):
    """Verify every active module in api and src imports without syntax or NameError defects."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    module = importlib.import_module(module_name)
    assert module is not None


def test_package_all_exports_resolve():
    """Verify src.dataset.__all__ and src.context.__all__ exports resolve cleanly."""
    import src.context as ctx_pkg
    import src.dataset as ds_pkg

    for name in ds_pkg.__all__:
        assert hasattr(ds_pkg, name), f"Missing export in src.dataset: {name}"
    for name in ctx_pkg.__all__:
        assert hasattr(ctx_pkg, name), f"Missing export in src.context: {name}"


def test_src_imports_have_no_filesystem_side_effects(tmp_path: Path):
    """Importing src modules from an empty working directory must not create data/ directories."""
    modules_to_import = [m for m in ACTIVE_SOURCE_MODULES if m.startswith("src")]
    script = (
        f"import sys, importlib; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        f"[importlib.import_module(m) for m in {modules_to_import!r}]"
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Subprocess import failed: {proc.stderr}"
    created_entries = [str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*")]
    assert created_entries == [], f"Import created unexpected filesystem entries: {created_entries}"


def test_chronological_split_manager_valid_roundtrip():
    """Verify ChronologicalSplitManager passes >=24h purge buffers and returns valid indices."""
    from src.dataset.split import ChronologicalSplitManager

    mgr = ChronologicalSplitManager(_make_split_metadata())
    assert mgr.verify_no_overlap() is True
    assert list(mgr.get_split_indices("train")) == [0]
    assert list(mgr.get_split_indices("val")) == [1]
    assert list(mgr.get_split_indices("test")) == [2]

    summary = mgr.summarize_splits()
    assert summary["total_windows"] == 3
    assert summary["splits"]["train"]["window_count"] == 1
    assert summary["splits"]["val"]["window_count"] == 1
    assert summary["splits"]["test"]["window_count"] == 1


@pytest.mark.parametrize(
    ("kwargs", "expected_msg"),
    [
        ({"train_end": "2021-02-07 01:00:00", "val_start": "2021-02-07 00:00:00"}, "train-val temporal gap"),
        ({"train_end": "2021-02-06 12:00:00", "val_start": "2021-02-07 00:00:00"}, "train-val temporal gap"),
        ({"val_end": "2021-07-22 01:00:00", "test_start": "2021-07-22 00:00:00"}, "val-test temporal gap"),
        ({"val_end": "2021-07-21 12:00:00", "test_start": "2021-07-22 00:00:00"}, "val-test temporal gap"),
    ],
)
def test_chronological_split_manager_rejects_overlap_and_short_purge_gaps(kwargs, expected_msg: str):
    """Verify overlap and <24h purge buffer checks (including repaired line 121 val-test check)."""
    from src.dataset.split import ChronologicalSplitManager

    mgr = ChronologicalSplitManager(_make_split_metadata(**kwargs))
    with pytest.raises(AssertionError, match=expected_msg):
        mgr.verify_no_overlap()


def test_chronological_split_manager_invalid_schema_and_split_name():
    """Verify explicit ValueError checks for missing columns and unknown split names."""
    from src.dataset.split import ChronologicalSplitManager

    with pytest.raises(ValueError, match="Missing required column"):
        ChronologicalSplitManager(pd.DataFrame([{"window_id": 0}]))

    mgr = ChronologicalSplitManager(_make_split_metadata())
    with pytest.raises(ValueError, match="Unknown split"):
        mgr.get_split_indices("dev")


def test_missing_artifact_error_handling(tmp_path: Path, monkeypatch):
    """Verify explicit FileNotFoundError and graceful fallback when interim/stats files are absent."""
    from src.context.context_builder import EnvironmentalContextBuilder
    from src.dataset.normalization import FeatureNormalizer
    from src.preprocessing import build_windows

    missing_stats = tmp_path / "missing_normalization_stats.json"
    with pytest.raises(FileNotFoundError, match="Statistics file not found"):
        FeatureNormalizer.load(missing_stats)

    monkeypatch.setattr(build_windows, "INPUT_ALIGNED_PATH", tmp_path / "missing_aligned.parquet")
    with pytest.raises(FileNotFoundError):
        build_windows.run_phase_3()

    builder = EnvironmentalContextBuilder(station_metadata_path=tmp_path / "missing_stations.csv")
    assert builder.station_info == {}


def test_placeholder_modules_raise_not_implemented_explicitly():
    """Confirm Phase 4C evaluation placeholder remains explicit and Phase 4B-R.3 orchestrators validate inputs."""
    from src.dataset.windowing import create_sliding_windows
    from src.evaluation.metrics import compute_imputation_metrics
    from src.preprocessing.pipeline import run_preprocessing_pipeline

    with pytest.raises(ValueError, match="Must provide either aligned_parquet_path or df_aligned"):
        create_sliding_windows()
    plan_res = run_preprocessing_pipeline(dry_run=True)
    assert plan_res["status"] == "DRY_RUN"
    with pytest.raises(NotImplementedError):
        compute_imputation_metrics()
