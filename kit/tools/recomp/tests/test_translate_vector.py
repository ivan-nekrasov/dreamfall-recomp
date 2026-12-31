"""AVX is a trap in place, as the rest of the unmodelled vector set is.

Delphi's Move has an AVX path beside its SSE one, chosen by a CPUID test this
kit's recomp_cpuid never passes, so it is never run. The translator could not
parse a YMM operand, though, and refused the whole function over it; Move is
called from everywhere, so Siege of Avalon's build reported 404 undeliverable
calls, all but one of them to that single function.
"""
from test_translate_insns import Case, T, translate_case

BASE = 0x0D02F400


def test_an_avx_instruction_becomes_a_trap_rather_than_losing_its_function():
    case = Case("avx_in_move", BASE,
                [(0, "VMOVUPS YMM1,ymmword ptr [EAX]"), (4, "RET")],
                "c5 fc 10 08 c3")
    text = translate_case(case)  # no TranslateError
    assert "recomp_unmodelled(c, %s)" % T.hexlit(BASE) in text


def test_the_vector_rule_names_ymm_registers_and_ymmword_operands():
    assert T.is_vector_insn("VMOVUPS", ["YMM1", "ymmword ptr [EAX]"])
    assert T.is_vector_insn("VPXOR", ["YMM0", "YMM0", "YMM0"])
    assert not T.is_vector_insn("MOV", ["EAX", "dword ptr [EBX]"])


def test_femms_opens_an_amd_only_path_and_traps():
    case = Case("femms", BASE, [(0, "FEMMS"), (2, "RET")], "0f 0e c3")
    assert "recomp_unmodelled(c, %s)" % T.hexlit(BASE) in translate_case(case)


def test_a_segment_push_and_pop_move_esp_by_four():
    # Checked on the emitted C: Unicorn has no descriptor table, so it faults after a POP ES.
    case = Case("seg", BASE, [(0, "PUSH ES"), (1, "POP ES"), (2, "RET")], "06 07 c3")
    text = translate_case(case)
    push, pop = text.index("c->r[4] -= 4;"), text.index("c->r[4] += 4;")
    assert push < pop


def test_capstone_and_ghidra_spell_fcomip_differently():
    # Recovered code comes from capstone ("fcompi"); a body holding one used to be refused silently.
    assert T.Image.MNEM_ALIAS["FCOMPI"] == "FCOMIP"
    assert T.Image.MNEM_ALIAS["FUCOMPI"] == "FUCOMIP"


def test_a_recovered_locked_instruction_keeps_its_operand():
    # INC with LOCK used to lose "dword ptr [ESI]" and refuse the whole body.
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    image = T.Image.__new__(T.Image)
    ins = image.to_insn(next(md.disasm(b"\xf0\xff\x06", BASE)))
    assert (ins.mnem, ins.rep, ins.ops) == ("INC", "LOCK", ["dword ptr [ESI]"])
