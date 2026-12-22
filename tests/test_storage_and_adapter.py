from pathlib import Path
import pytest
from src.adapters.niriksha_v2_adapter import to_niriksha_pre_qualifier_pack, to_niriksha_template_fields
from src.agents.global_linker import link_and_audit_bundle, merge_companion_into_bundle, merge_gate_rules
from src.contracts.common import GlobalFrameworkContext, ProvenanceSpan
from src.contracts.eligibility import EligibilityGateRule
from src.contracts.section import (
    SectionRequirementContract,
    SemanticEvidenceSpec,
    VariableAndMathContract,
    VariableImportSpec,
)
from src.storage.triple_store import SandboxTripleStore, deterministic_hash_embedding


def test_variable_linker_resolves_rf_vs_rdf_and_flags_conflicting_gates():
    sec_5_1 = SectionRequirementContract(
        section_code="5.1",
        title="Student-Faculty Ratio",
        math=VariableAndMathContract(exports_variables=["S", "DS"]),
    )
    sec_5_2 = SectionRequirementContract(
        section_code="5.2",
        title="Faculty Qualification",
        math=VariableAndMathContract(imports_variables=[VariableImportSpec(symbol="S", hint="as per section 5.1")]),
    )
    sec_6_1_2_2 = SectionRequirementContract(
        section_code="6.1.2.2",
        title="Faculty FDP Participation",
        math=VariableAndMathContract(imports_variables=[VariableImportSpec(symbol="DS")]),
    )

    bundle = link_and_audit_bundle(
        context=GlobalFrameworkContext(framework_code="NBA_TEST", total_marks_target=1000.0, unit_marks_targets={"1": 1000.0}),
        sections=[sec_5_1, sec_5_2, sec_6_1_2_2],
        gates=[],
    )
    assert bundle.sections[1].math.imports_variables[0].provider_section_code == "5.1"
    assert bundle.sections[2].math.imports_variables[0].provider_section_code == "5.1"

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
    merged_gates, issues = merge_gate_rules([g1], [g2])
    assert any(i.code == "CONFLICTING_GATE_RULE" for i in issues)
    assert any(r.verification_status == "NEEDS_HUMAN_REVIEW" for r in merged_gates)


@pytest.mark.asyncio
async def test_triple_store_roundtrip_companion_merge_and_niriksha_adapter(tmp_path: Path):
    sec_2_2 = SectionRequirementContract(
        section_code="2.2",
        title="Quality of Student Capstone Project",
        marks=25.0,
        source_pages=[14],
        semantic_evidence=SemanticEvidenceSpec(
            intent_summary="Evaluate capstone project rigor, prototypes, ethics, safety, and PO/PSO mapping.",
            expected_evidence_artifacts=["Capstone project evaluation register", "Project-to-PO/PSO mapping matrix"],
            mandatory_dimensions=["Environment & sustainability", "Working prototype demo", "PO/PSO justification"],
            entity_grain="PROJECT",
        ),
    )
    base_bundle = link_and_audit_bundle(
        context=GlobalFrameworkContext(framework_code="NBA_TIER1_2024", total_marks_target=25.0),
        sections=[sec_2_2],
        gates=[],
        source_files=["sar.pdf"],
    )
    pq_rule = EligibilityGateRule(
        rule_code="PQ_NBA_PHD",
        title="Ph.D. Faculty >= 20%",
        category="FACULTY",
        linked_variables=["phd_pct"],
        pass_expression="phd_pct >= 20.0",
        provenance=ProvenanceSpan(pdf_filename="pq_manual.pdf", page_number=1, verbatim_quote="At least 20% faculty with Ph.D."),
    )
    merged = merge_companion_into_bundle(
        base_bundle,
        companion_filename="pq_manual.pdf",
        companion_sections=[],
        companion_gates=[pq_rule],
    )

    store = SandboxTripleStore(base_dir=tmp_path, embed_fn=deterministic_hash_embedding)
    try:
        receipt = await store.save_bundle(merged)
        assert receipt["qdrant_template_points"] == 1
        assert receipt["qdrant_prequal_points"] == 1

        loaded = await store.load_bundle("NBA_TIER1_2024")
        fields = to_niriksha_template_fields(loaded)
        assert fields[0]["section_code"] == "2.2"
        assert "sec_2_2_evidence" not in fields[0]["source_requirements"]["expected_doc_types"]
        assert len(fields[0]["source_requirements"]["mandatory_dimensions"]) == 3

        pq_pack = to_niriksha_pre_qualifier_pack(loaded)
        assert pq_pack["rules"][0]["rule_code"] == "PQ_NBA_PHD"
    finally:
        store.close()
