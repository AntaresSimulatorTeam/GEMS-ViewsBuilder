# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging

from psutil import cpu_count

"""
Purpose of this algorithm is avoidance of extra context switching and extra overhead of thread management
For now we can assume that GVB run will happen on a single machine isolated from other processes
"""
LOGICAL_CORES = (cpu_count(logical=True) or 1) - 1  # -1 because of the main thread
PHYSICAL_CORES = (cpu_count(logical=False) or 1) - 1  # or 1 because cpu_count could return None


def schedule_cores(view_config_number: int) -> tuple[int, int]:
    if check_cores_availability(view_config_number, False):
        return compute_cores_per_task(view_config_number, False)
    elif check_cores_availability(view_config_number, True):
        return compute_cores_per_task(view_config_number, True)
    else:
        logging.info("Expect slower performance due to low number of cores")
        if view_config_number >= LOGICAL_CORES:
            return min(view_config_number, LOGICAL_CORES), 1
        else:
            return view_config_number, LOGICAL_CORES - view_config_number


def check_cores_availability(view_config_number: int, logical: bool) -> bool:
    cores = LOGICAL_CORES if logical else PHYSICAL_CORES

    if not check_view_config_fit_in_cores(view_config_number, cores):
        return False

    cores -= view_config_number

    if not check_lower_bound(cores, logical):
        return False

    logg_cores_availability_for_pattern_aggregator(cores, logical)
    return True


def compute_cores_per_task(view_config_number: int, logical: bool) -> tuple[int, int]:
    cores = LOGICAL_CORES if logical else PHYSICAL_CORES
    return view_config_number, cores - view_config_number


def check_view_config_fit_in_cores(num_view_configs: int, num_cores: int) -> bool:
    if num_view_configs > num_cores:
        logging.info(f"Input view config number {num_view_configs} is greater than {num_cores} cores")
        return False
    logging.info(f"View config number {num_view_configs} fits in {num_cores} cores")
    logging.info(f"Remaining cores: {num_cores - num_view_configs}")
    return True


def check_lower_bound(num_cores: int, logical: bool) -> bool:
    if num_cores <= 0:
        logging.info(f"No {'logical' if logical else 'physical'}  cores available for pattern aggregator")
        return False
    return True


def logg_cores_availability_for_pattern_aggregator(num_cores: int, logical: bool) -> None:
    logging.info(
        f"Number of {'logical' if logical else 'physical'} cores available for pattern aggregator: {num_cores}"
    )
