# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0


class PatternAggregatorParallelExecutor:
    def __init__(self, num_workers: int) -> None:
        self.num_workers = num_workers
        # init thread pool with num_workers threads

    """
    def get_executor(self) -> ThreadPoolExecutor:
        return self.executor
    """
