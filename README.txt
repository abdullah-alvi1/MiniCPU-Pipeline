MINI-CPU (5-stage pipelined CPU) - SHORT VERSION  (for Logisim 2.7.1)
=======================================================================
3 files:  minicpu.py   CPU_logisim.circ   README.txt
Both files run the SAME small program (8 instructions) and must give the SAME answer.

THE PROGRAM
  ADDI R1,R0,5 | ADDI R2,R0,3 | ADD R3,R1,R2 (forwarding) | SW R3,0(R0) | LW R4,0(R0)
  ADD R5,R4,R1 (load-use stall) | BEQ R0,R0,end (branch taken = flush) | ADDI R6,R0,9 (skipped) | HALT

CORRECT ANSWER (use this to VERIFY both files)
  R1=5  R2=3  R3=8  R4=8  R5=13  R6=0     CYCLES = 15     INSTRS = 8     1 stall, 1 flush


=========== FILE 1: minicpu.py  (Python, easiest) ===========
  1. Unzip the folder.
  2. Open Terminal.
  3. Go into the folder:    cd ~/Downloads/MiniCPU        (use the real folder path)
  4. Run:                   python3 minicpu.py            (Windows: python minicpu.py)
  5. You see a table (one row per clock cycle; columns IF ID EX MEM WB) with notes
     STALL / FLUSH / fwdA / fwdB, then the registers.
  6. VERIFY: the last line must say  PASS.
  Extra: python3 minicpu.py off  -> hazard units OFF: wrong answer, last line says FAIL (this is correct:
         it proves forwarding and stall units are needed).


=========== FILE 2: CPU_logisim.circ  (Logisim 2.7.1) ===========
  1. Open Logisim 2.7.1 (the version you already have).
  2. File > Open > CPU_logisim.circ.     Zoom with the box at the bottom-left of the window (75% is fine).
     There are no switches to set. Everything is already inside.
  3. Menu bar at the TOP OF THE SCREEN:  Simulate > Reset Simulation   (Cmd+R).
     The boxes on the left change from XXXX to 0.         <- do not skip this
  4. Simulate > Tick Frequency > 4 Hz        (optional: makes it run faster than the default 1 Hz)
  5. Simulate > Ticks Enabled   (Cmd+K).  The CPU runs by itself, about 8 seconds.
     Or step by hand:  Simulate > Tick Once (Cmd+T)  TWICE = one clock cycle.
  6. Watch the far-left MONITOR column (scroll down with the mouse wheel):
        PC counts up, IF_ID_INSTR changes, STALL turns 1 once, FLUSH turns 1 once,
        FWD_A_SEL / FWD_B_SEL show 01 or 10 when forwarding is used.
  7. When  halt = 1  the CPU is finished. Press Cmd+K again to stop the clock.
  8. VERIFY: compare the boxes with the answer above:
        R1=5  R2=3  R3=8  R4=8  R5=13  R6=0     CYCLES=15     INSTRS=8
     Same as the Python answer = your CPU works.
  To run again: Simulate > Reset Simulation, then step 5.

  If the boxes show XXXX: you have not done step 3 yet (use the menu with the mouse, not only the keys).

FOR VIVA
  IF fetch | ID decode, register read, load-use detection | EX ALU, forwarding, branch decision | MEM data memory | WB write register
  Stall = load-use hazard (1 bubble). Flush = branch taken (2 wrong-path instructions removed).
  Cycles = instructions + 4 (pipeline fill) + stalls + 2 x taken branches  =  8 + 4 + 1 + 2 = 15
