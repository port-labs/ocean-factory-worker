from factory.contract import FactoryContract


def test_contract_defaults() -> None:
    contract = FactoryContract({})
    assert contract.model == "mock"
    assert contract.playbook is None
    assert contract.mode is None
    assert contract.majors == ("v1",)


def test_contract_reads_stage_config() -> None:
    contract = FactoryContract(
        {"model": "fast", "playbook": "security", "mode": "implement"}
    )
    assert contract.model == "fast"
    assert contract.playbook == "security"
    assert contract.mode == "implement"
