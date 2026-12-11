from quant_nanggroe.observability import get_logger

log = get_logger("fixtures/complete")


def run(ok: bool) -> None:
    if ok:
        log.ok("fixture_ok")
    else:
        log.error("fixture_error")
