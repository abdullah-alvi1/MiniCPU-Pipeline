#!/usr/bin/env python3
"""
Mini-CPU: 5-stage pipelined 16-bit CPU (IF, ID, EX, MEM, WB) with
forwarding, load-use stall and branch flush.  ONE file, nothing to install.

  python3 minicpu.py        run the demo program, show pipeline + result + PASS/FAIL check
  python3 minicpu.py off    same program with hazard units OFF (shows WRONG result)
  (Windows: use  python  instead of  python3)
"""
import sys, re

# ---------------- the demo program (same one that is inside the Logisim circuit) ----------------
PROGRAM = """
    ADDI R1, R0, 5
    ADDI R2, R0, 3
    ADD  R3, R1, R2      ; forwarding      -> R3 = 8
    SW   R3, 0(R0)
    LW   R4, 0(R0)       ; R4 = 8
    ADD  R5, R4, R1      ; load-use stall  -> R5 = 13
    BEQ  R0, R0, end     ; branch taken    -> flush
    ADDI R6, R0, 9       ; skipped (wrong path)
end: HALT
"""
EXPECTED = dict(R=[5, 3, 8, 8, 13, 0], cycles=15, instrs=8, stalls=1, flushes=1)

# ---------------- assembler ----------------
FUNC = dict(ADD=0, SUB=1, AND=2, OR=3, XOR=4, SLT=5, SLL=6, SRL=7)
OPC = dict(ADDI=1, ORI=2, LW=3, SW=4, BEQ=5, BNE=6, JMP=7, HALT=8)

def assemble(text):
    labels, prog = {}, []
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        while ":" in line:
            lab, line = line.split(":", 1)
            labels[lab.strip()] = len(prog); line = line.strip()
        if line:
            p = line.replace(",", " ").split()
            prog.append((p[0].upper(), p[1:]))
    words, names = [], []
    R = lambda t: int(t[1])
    for pc, (mn, o) in enumerate(prog):
        if mn in FUNC:   w = (R(o[0]) << 9) | (R(o[1]) << 6) | (R(o[2]) << 3) | FUNC[mn]
        elif mn in ("ADDI", "ORI"):
            w = (OPC[mn] << 12) | (R(o[0]) << 9) | (R(o[1]) << 6) | (int(o[2]) & 63)
        elif mn in ("LW", "SW"):
            m = re.fullmatch(r"(-?\d+)\((R\d)\)", o[1])
            w = (OPC[mn] << 12) | (R(o[0]) << 9) | (R(m.group(2)) << 6) | (int(m.group(1)) & 63)
        elif mn in ("BEQ", "BNE"):
            w = (OPC[mn] << 12) | (R(o[0]) << 9) | (R(o[1]) << 6) | ((labels[o[2]] - pc - 1) & 63)
        elif mn == "JMP": w = (7 << 12) | labels[o[0]]
        else:            w = 8 << 12                      # HALT
        words.append(w); names.append(mn + " " + ",".join(o))
    return words, names

# ---------------- ALU ----------------
M = 0xFFFF
def s16(v): return v - 0x10000 if v & 0x8000 else v
def alu(op, a, b):
    return [(a + b) & M, (a - b) & M, a & b, a | b, a ^ b, int(s16(a) < s16(b)),
            (a << (b & 15)) & M, a >> (b & 15)][op]

# ---------------- control unit (decode) ----------------
def decode(i):
    op, fn = i >> 12, i & 7
    c = dict(rw=0, mtr=0, mr=0, mw=0, src=0, br=0, bne=0, jmp=0, aluop=0, usea=0, useb=0, halt=0, isr=0, isj=0)
    if op == 0:   c.update(rw=1, usea=1, useb=1, isr=1, aluop=fn)
    elif op == 1: c.update(rw=1, src=1, usea=1)
    elif op == 2: c.update(rw=1, src=1, usea=1, aluop=3)
    elif op == 3: c.update(rw=1, mtr=1, mr=1, src=1, usea=1)
    elif op == 4: c.update(mw=1, src=1, usea=1, useb=1)
    elif op == 5: c.update(br=1, usea=1, useb=1)
    elif op == 6: c.update(bne=1, usea=1, useb=1)
    elif op == 7: c.update(jmp=1, isj=1)
    elif op == 8: c.update(halt=1)
    return c

# ---------------- the pipeline ----------------
def run(words, names, fwd=True, stall_on=True, show=False, max_cycles=400):
    imem = words + [0] * 4096
    dmem, R, pc = [0] * 4096, [0] * 8, 0
    NOP = dict(valid=0, rw=0, rd=0, mtr=0, mr=0, mw=0, halt=0, alu=0, b=0, mem=0, ipc=0, c=decode(0xF000))
    ifid = dict(instr=0, pc1=0, valid=0, ipc=0)
    idex, exmem, memwb = dict(NOP, rs=0, rt=0, ra=0, rb=0, imm=0, pc1=0), dict(NOP), dict(NOP)
    cycles = instrs = stalls = flushes = 0
    done = False
    if show:
        print("%-4s| %-15s| %-15s| %-15s| %-15s| %-15s| note" % ("cyc", "IF", "ID", "EX", "MEM", "WB"))
        print("-" * 100)
    for _ in range(max_cycles):
        # WB (register file written first half of cycle)
        wb = memwb["mem"] if memwb["mtr"] else memwb["alu"]
        if memwb["rw"] and memwb["rd"]: R[memwb["rd"]] = wb
        # ID
        ins = ifid["instr"]; c = decode(ins)
        rd_, rs_, rt_ = (ins >> 9) & 7, (ins >> 6) & 7, (ins >> 3) & 7
        addrB = rt_ if c["isr"] else rd_
        ra, rb = (R[rs_] if rs_ else 0), (R[addrB] if addrB else 0)
        imm = ins & 0xFFF if c["isj"] else (ins & 63) | (0xFFC0 if ins & 32 else 0)
        # EX (with forwarding)
        e = idex["c"]
        def sel(r):
            if fwd and exmem["rw"] and exmem["rd"] == r: return 1
            if fwd and memwb["rw"] and memwb["rd"] == r: return 2
            return 0
        sa, sb = sel(idex["rs"]), sel(idex["rt"])
        fa = [idex["ra"], exmem["alu"], wb][sa]
        fb = [idex["rb"], exmem["alu"], wb][sb]
        res = alu(e["aluop"], fa, idex["imm"] if e["src"] else fb)
        eq = fa == fb
        flush = int(idex["valid"] and ((e["br"] and eq) or (e["bne"] and not eq) or e["jmp"]))
        target = idex["imm"] & 0xFFF if e["jmp"] else (idex["pc1"] + idex["imm"]) & 0xFFF
        # hazard detection: load-use
        lu = idex["valid"] and e["mr"] and ((idex["rd"] == rs_ and c["usea"]) or (idex["rd"] == addrB and c["useb"]))
        stall = int(stall_on and lu)
        # MEM
        if exmem["mw"]: dmem[exmem["alu"] & 0xFFF] = exmem["b"]
        memdata = dmem[exmem["alu"] & 0xFFF]
        pc_en = (not (stall or c["halt"])) or flush
        # print this cycle
        if not done: cycles += 1; instrs += memwb["valid"]
        stalls += stall; flushes += flush
        if show:
            nm = lambda s: names[s["ipc"]] if s["valid"] else "-"
            note = ("STALL (load-use) " if stall else "") + ("FLUSH (branch/jump taken) " if flush else "") \
                   + ("fwdA " if sa else "") + ("fwdB" if sb and not e["src"] else "")
            fetch = names[pc] if pc_en and pc < len(names) else "-"
            print("%-4d| %-15s| %-15s| %-15s| %-15s| %-15s| %s" %
                  (cycles, fetch, nm(ifid), nm(idex), nm(exmem), nm(memwb), note.strip()))
        if memwb["halt"]: done = True
        # next state
        n_wb = dict(valid=exmem["valid"], rw=exmem["rw"], rd=exmem["rd"], mtr=exmem["mtr"], halt=exmem["halt"],
                    alu=exmem["alu"], mem=memdata, ipc=exmem["ipc"])
        n_mem = dict(valid=idex["valid"], rw=idex["rw"], rd=idex["rd"], mtr=e["mtr"], mr=e["mr"], mw=e["mw"],
                     halt=idex["halt"], alu=res, b=fb, ipc=idex["ipc"])
        bub = stall or flush
        n_ex = dict(valid=0 if bub else ifid["valid"], rw=0 if bub else int(c["rw"] and rd_ != 0), rd=rd_,
                    halt=0 if bub else int(c["halt"] and ifid["valid"]), c=decode(0xF000) if bub else c,
                    rs=rs_, rt=addrB, ra=ra, rb=rb, imm=imm, pc1=ifid["pc1"], ipc=ifid["ipc"],
                    mtr=0, mr=0, mw=0, alu=0, b=0, mem=0)
        if pc_en:
            ifid = dict(instr=0 if flush else imem[pc], pc1=(pc + 1) & 0xFFF, valid=0 if flush else 1, ipc=pc)
            pc = target if flush else (pc + 1) & 0xFFF
        elif c["halt"]:
            ifid = dict(ifid, valid=0)          # HALT has been sent on; stop fetching
        memwb, exmem, idex = n_wb, n_mem, n_ex
        if done: break
    return dict(R=R, mem={i: v for i, v in enumerate(dmem) if v}, cycles=cycles, instrs=instrs,
                stalls=stalls, flushes=flushes, halted=done)

# ---------------- main ----------------
if __name__ == "__main__":
    on = "off" not in [a.lower() for a in sys.argv[1:]]
    words, names = assemble(PROGRAM)
    print("Mini-CPU demo   [hazard units %s]\n" % ("ON" if on else "OFF"))
    r = run(words, names, fwd=on, stall_on=on, show=True)
    print("\nRegisters : " + " ".join("R%d=%d" % (i, r["R"][i]) for i in range(1, 7)))
    print("Memory    :", r["mem"])
    print("Cycles=%d  Instructions=%d  CPI=%.2f  Stalls=%d  Flushes=%d" %
          (r["cycles"], r["instrs"], r["cycles"] / r["instrs"], r["stalls"], r["flushes"]))
    ok = (r["R"][1:7] == EXPECTED["R"] and r["cycles"] == EXPECTED["cycles"] and r["instrs"] == EXPECTED["instrs"]
          and r["stalls"] == EXPECTED["stalls"] and r["flushes"] == EXPECTED["flushes"])
    print("\nCHECK vs expected (R1=5 R2=3 R3=8 R4=8 R5=13 R6=0, 15 cycles, 8 instr, 1 stall, 1 flush):",
          "PASS" if ok else "FAIL" + ("  <- expected when hazard units are OFF" if not on else ""))
