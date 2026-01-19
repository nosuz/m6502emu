        .export _cputc

        .segment "CODE"

.proc _cputc
        jsr $FDED
        rts
.endproc
