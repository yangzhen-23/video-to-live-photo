# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from threading import Event, Lock

from PySide6.QtCore import QObject, Signal, Slot


class ProbeWorker(QObject):
    succeeded = Signal(object, object)
    finished = Signal()

    def __init__(self, probe_fn, paths: tuple[Path, ...], toolchain) -> None:
        super().__init__()
        self.probe_fn = probe_fn
        self.paths = paths
        self.toolchain = toolchain
        self._cancel = Event()

    def cancel(self) -> None:
        self._cancel.set()

    @Slot()
    def run(self) -> None:
        videos = {}
        errors = []
        try:
            for path in self.paths:
                if self._cancel.is_set():
                    return
                try:
                    info = self.probe_fn(path, self.toolchain)
                    if info.duration < 1:
                        raise ValueError("视频不足 1 秒")
                    videos[path] = info
                except Exception as exc:
                    errors.append(f"{path.name}：{exc}")
            if not self._cancel.is_set():
                self.succeeded.emit(videos, errors)
        finally:
            self.finished.emit()


class ConversionWorker(QObject):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, converter, options) -> None:
        super().__init__()
        self.converter = converter
        self.options = options
        self._cancel = Event()

    @Slot()
    def run(self) -> None:
        try:
            result = self.converter.convert(
                self.options,
                progress=self.progress.emit,
                cancel=self._cancel.is_set,
            )
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()

    @Slot()
    def cancel(self) -> None:
        self._cancel.set()


class BatchConversionWorker(QObject):
    progress = Signal(int, str)
    saved = Signal(int, object)
    completed = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, converter, options, max_workers: int = 1) -> None:
        super().__init__()
        self.converter = converter
        self.options = tuple(options)
        self.max_workers = max(1, min(2, max_workers, len(self.options)))
        self._cancel = Event()
        self._percentages = [0] * len(self.options)
        self._progress_lock = Lock()

    def _convert(self, index: int):
        if self._cancel.is_set():
            raise RuntimeError("用户取消了转换")
        total = len(self.options)

        def relay(value: int, text: str) -> None:
            with self._progress_lock:
                self._percentages[index] = value
                overall = round(sum(self._percentages) / total)
                self.progress.emit(overall, f"[片段 {index + 1}/{total}] {text}")

        return self.converter.convert(
            self.options[index], progress=relay, cancel=self._cancel.is_set
        )

    def _parallel(self):
        # Do not enqueue the whole batch. On failure let in-flight publications finish.
        next_index = 0
        failures = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            pending = {}
            while True:
                while (
                    not failures and not self._cancel.is_set()
                    and len(pending) < self.max_workers and next_index < len(self.options)
                ):
                    pending[pool.submit(self._convert, next_index)] = next_index
                    next_index += 1
                if not pending:
                    break
                finished, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in finished:
                    index = pending.pop(future)
                    try:
                        bundle = future.result()
                    except Exception as exc:
                        failures.append(f"片段 {index + 1}：{exc}")
                    else:
                        yield index, bundle
        if self._cancel.is_set():
            raise RuntimeError("用户取消了转换")
        if failures:
            raise RuntimeError("\n".join(failures))

    @Slot()
    def run(self) -> None:
        bundles = {}
        total = len(self.options)
        try:
            if total == 0:
                raise ValueError("没有可转换的片段")
            results = (
                self._parallel() if self.max_workers > 1
                else ((i, self._convert(i)) for i in range(total))
            )
            for index, bundle in results:
                bundles[index] = bundle
                self.saved.emit(index, bundle)
            self.completed.emit(tuple(bundles[i] for i in range(total)))
        except Exception as exc:
            original = str(exc)
            message = (
                original
                if "取消" in original or self.max_workers > 1
                else f"片段 {len(bundles) + 1}：{original}"
            )
            self.failed.emit(message)
        finally:
            self.finished.emit()

    @Slot()
    def cancel(self) -> None:
        self._cancel.set()
