from src.agents.global_linker import merge_gate_rules, resolve_cross_section_variables
from src.contracts.common import ProvenanceSpan
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.section import SectionRequirementContract, VariableAndMathContract, VariableImportSpec


def test_resolves_unique_variable_providers_and_flags_conflicting_gates():
    s51 = SectionRequirementContract(
        section_code="5.1", title="SFR",
        math=VariableAndMathContract(exports_variables=["S", "DS"]),
    )
    s52 = SectionRequirementContract(
        section_code="5.2", title="Faculty Qual",
        math=VariableAndMathContract(imports_variables=[VariableImportSpec(symbol="S")]),
    )
    s61 = SectionRequirementContract(
        section_code="6.1.2.2", title="FDP",
        math=VariableAndMathContract(imports_variables=[VariableImportSpec(symbol="DS")]),
    )
    issues = resolve_cross_section_variables([s51, s52, s61])
    assert issues == []
    assert s52.math.imports_variables[0].provider_section_code == "5.1"
    assert s61.math.imports_variables[0].provider_section_code == "5.1"

    g1 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 25.0",
        provenance=ProvenanceSpan(pdf_filename="sar.pdf", page_number=32, verbatim_quote="SFR <= 25:1"),
    )
    g2 = EligibilityGateRule(
        rule_code="PQ_SFR", title="SFR", category="FACULTY", mandatory=True,
        linked_variables=["avg_sfr"], pass_expression="avg_sfr <= 20.0",
        provenance=ProvenanceSpan(pdf_filename="pq.pdf", page_number=2, verbatim_quote="SFR <= 20:1"),
    )
    merged, g_issues = merge_gate_rules([g1], [g2])
    assert any(i.code == "CONFLICTING_GATE_RULE" for i in g_issues)
    assert any(r.verification_status == "NEEDS_HUMAN_REVIEW" for r in merged)
