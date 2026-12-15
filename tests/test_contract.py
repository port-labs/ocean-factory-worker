from factory.contract import FactoryContract


def test_contract_defaults() -> None:
    contract = FactoryContract({})
    assert contract.model == "mock"
    assert contract.playbook is None


def test_contract_reads_stage_config() -> None:
    contract = FactoryContract({"model": "fast", "playbook": "security"})
    assert contract.model == "fast"
    assert contract.playbook == "security"
