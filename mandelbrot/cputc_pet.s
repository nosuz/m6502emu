        .export _cputc

        .segment "CODE"

.proc _cputc
        jsr $FFD2
        rts
.endproc
