# Copyright 2026, RTE (https://www.rte-france.com)
# SPDX-License-Identifier: MPL-2.0

import logging

from psutil import cpu_count


def schedule_cores(view_config_number: int) -> tuple[int, int]:
    if check_cores_availability(view_config_number, False):
        return compute_cores_per_task(view_config_number, False)
    elif check_cores_availability(view_config_number, True):
        return compute_cores_per_task(view_config_number, True)
    else:
        logging.warning("Expect slower performance due to low number of cores")
        vc_workers, remaining_cores = compute_cores_per_task(view_config_number, True)
        if vc_workers > 0 and remaining_cores <= 0:
            return vc_workers, 1
        else:
            return 1, 1  # sequential run


def check_cores_availability(view_config_number: int, logical: bool) -> bool:
    """
    cpu_count(logical=logical)-1 because of the main thread, in order for maximum optimization we want to optimize os interupts
    logical: True -> use logical cores in computation
    """
    cores = (cpu_count(logical=logical) or 1) - 1

    if not check_view_config_fit_in_cores(view_config_number, cores):
        return False
    num_workers_view_config = cores - view_config_number

    cores = cores - num_workers_view_config

    if not check_lower_bound(cores, logical):
        return False

    logg_cores_availability_for_pattern_aggregator(cores, logical)
    return True


def compute_cores_per_task(view_config_number: int, logical: bool) -> tuple[int, int]:
    cores = (cpu_count(logical=logical) or 1) - 1
    if cores >= view_config_number:
        return view_config_number, cores - view_config_number if cores - view_config_number > 0 else 1
    else:
        return 1, 1


def check_view_config_fit_in_cores(num_view_configs: int, num_cores: int) -> bool:
    if num_view_configs > num_cores:
        logging.info(f"Input view config number {num_view_configs} is greater than {num_cores} cores")
        return False
    logging.info(f"View config number {num_view_configs} fits in {num_cores} cores")
    logging.info(f"Remaining cores: {num_cores - num_view_configs}")
    return True


def check_lower_bound(num_cores: int, logical: bool) -> bool:
    if num_cores <= 0:
        logging.info(
            f"No {'logical' if logical else 'physical'}  cores available for pattern aggregator, we will use {'logical' if logical else 'physical'} cores instead"
        )
        return False
    return True


def logg_cores_availability_for_pattern_aggregator(num_cores: int, logical: bool) -> None:
    logging.info(
        f"Number of {'logical' if logical else 'physical'} cores available for pattern aggregator: {num_cores}"
    )
