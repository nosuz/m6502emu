.PHONY: mandelbrot mandelbrot_apple2 mandelbrot_pet clean

CC65 = cc65
CA65 = ca65
LD65 = ld65

CFLAGS = -O -t none
ASFLAGS = -t none
LDFLAGS = -C m6502emu.cfg
LIBS = /usr/share/cc65/lib/none.lib

COMMON_OBJS = \
	mandelbrot.o \
	m6502emu_crt0.o

MANDELBROT_APPLE2 = mandelbrot_apple2.app
MANDELBROT_PET = mandelbrot_pet.app

mandelbrot: mandelbrot_apple2 mandelbrot_pet

mandelbrot_apple2: $(MANDELBROT_APPLE2)

$(MANDELBROT_APPLE2): $(COMMON_OBJS) cputc_apple2.o
	$(LD65) $(LDFLAGS) -o $@ $(COMMON_OBJS) cputc_apple2.o $(LIBS)

mandelbrot_pet: $(MANDELBROT_PET)

$(MANDELBROT_PET): $(COMMON_OBJS) cputc_pet.o
	$(LD65) $(LDFLAGS) -o $@ $(COMMON_OBJS) cputc_pet.o $(LIBS)

mandelbrot.o: mandelbrot.c
	$(CC65) $(CFLAGS) -o $(@:.o=.s) $<
	$(CA65) $(ASFLAGS) -o $@ $(@:.o=.s)

m6502emu_crt0.o: m6502emu_crt0.s
	$(CA65) $(ASFLAGS) -o $@ $<

cputc_apple2.o: cputc_apple2.s
	$(CA65) $(ASFLAGS) -o $@ $<

cputc_pet.o: cputc_pet.s
	$(CA65) $(ASFLAGS) -o $@ $<

clean:
	rm -f $(MANDELBROT_APPLE2) \
		$(MANDELBROT_PET) \
		mandelbrot.o \
		mandelbrot.s \
		m6502emu_crt0.o \
		cputc_apple2.o \
		cputc_pet.o
