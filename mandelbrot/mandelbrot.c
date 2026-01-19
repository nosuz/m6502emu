#include <stdint.h>

void __fastcall__ cputc(char ch);

int main(void) {
    const int width = 79;
    const int height = 25;
    const int maxit = 16;
    const char palette[] = "0123456789ABCDEF";
    const long scale = 10000L;
    const long x1 = -17862L;
    const long x2 = 17862L;
    const long y1 = -9999L;
    const long y2 = 9999L;
    const long xs = (x2 - x1) / (width - 1);
    const long ys = (y2 - y1) / (height - 1);
    const long limit = 4L * scale * scale;
    int x;
    int y;
    int i;

    for (y = 0; y < height; y++) {
        long cy = y1 + ys * (long)y;
        for (x = 0; x < width; x++) {
            long cx = x1 + xs * (long)x;
            long zx = cx;
            long zy = cy;

            for (i = 0; i < maxit; i++) {
                long zx2 = (zx * zx) / scale;
                long zy2 = (zy * zy) / scale;
                long t = zx2 - zy2 + cx;
                long zxy = (zx * zy) / scale;
                zy = (2L * zxy) + cy;
                zx = t;
                if ((zx * zx + zy * zy) > limit) {
                    break;
                }
            }

            if (i >= maxit) {
                cputc(' ');
            } else {
                if (i > 15) {
                    i = 15;
                }
                cputc(palette[i]);
            }
        }
        cputc('\r');
    }

    return 0;
}
