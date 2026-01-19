        .export __STARTUP__
        .import _main
        .import __BSS_RUN__, __BSS_SIZE__
        .import __STACK_TOP__
        .importzp sp, sreg

        .segment "ZEROPAGE"
zp_dst: .res 2
zp_cnt: .res 2

        .segment "STARTUP"
__STARTUP__:
        sei
        cld
        ldx #$FF
        txs

        lda #<__STACK_TOP__
        sta sp
        lda #>__STACK_TOP__
        sta sp+1
        lda #0
        sta sreg
        sta sreg+1

        ; clear .bss
        lda #<__BSS_RUN__
        sta zp_dst
        lda #>__BSS_RUN__
        sta zp_dst+1
        lda #<__BSS_SIZE__
        sta zp_cnt
        lda #>__BSS_SIZE__
        sta zp_cnt+1

        lda zp_cnt
        ora zp_cnt+1
        beq @call_main

        lda #0
@loop:  ldy #0
        sta (zp_dst),y
        inc zp_dst
        bne :+
        inc zp_dst+1
:       lda zp_cnt
        bne :+
        dec zp_cnt+1
:       dec zp_cnt
        lda zp_cnt
        ora zp_cnt+1
        bne @loop

@call_main:
        jsr _main
        brk
