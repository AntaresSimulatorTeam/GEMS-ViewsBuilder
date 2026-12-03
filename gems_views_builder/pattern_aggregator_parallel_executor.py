# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0


from concurrent.futures import ThreadPoolExecutor
from typing import ClassVar


class PatternAggregatorParallelExecutor:
    instance: ClassVar["PatternAggregatorParallelExecutor | None"] = None
    executor: ThreadPoolExecutor

    def __new__(cls, num_workers: int) -> "PatternAggregatorParallelExecutor":
        # Singleton
        instance = cls.instance
        if instance is None:
            instance = super().__new__(cls)
            instance.executor = ThreadPoolExecutor(max_workers=num_workers)
            cls.instance = instance
        return instance

    def get_executor(self) -> ThreadPoolExecutor:
        return self.executor
