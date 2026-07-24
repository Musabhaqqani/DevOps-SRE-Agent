from app.agents.live_deploy import _port_bindings_to_run_kwarg


def test_converts_docker_inspect_port_bindings_to_the_run_kwarg_format():
    inspect_format = {"8000/tcp": [{"HostIp": "", "HostPort": "8000"}]}

    assert _port_bindings_to_run_kwarg(inspect_format) == {"8000/tcp": "8000"}


def test_skips_container_ports_with_no_real_host_binding():
    inspect_format = {"8000/tcp": [{"HostIp": "", "HostPort": "8000"}], "9229/tcp": None}

    assert _port_bindings_to_run_kwarg(inspect_format) == {"8000/tcp": "8000"}


def test_handles_no_bindings_at_all():
    assert _port_bindings_to_run_kwarg({}) == {}
