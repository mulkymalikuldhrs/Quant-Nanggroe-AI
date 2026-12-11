from quant_nanggroe.observability import get_logger

log = get_logger("fixtures/missing_ok")


def run() -> None:
    log.error("only_error_is_logged")
