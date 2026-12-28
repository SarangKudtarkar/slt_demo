/* CPU-side PROXIES for each subsystem. Real SLT drives GPU/TPU/etc. through
 * their own stacks (Vulkan, NNAPI/LiteRT, V4L2...). Integer-only, so the
 * signature is identical on x86 and ARM. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define N 65536
static uint32_t in[N], out[N];

static void cpu(void) {                       /* ALU / multiply / branch mix */
    uint32_t x = 1;
    for (int i = 0; i < N; i++) {
        for (int k = 0; k < 200; k++) {
            x = x * 1664525u + 1013904223u;
            x ^= x >> 13;
        }
        out[i] = x;
    }
}
static void mem(void) {                       /* march-style pattern test */
    static const uint32_t pat[] = {0x00000000u, 0xFFFFFFFFu, 0xAAAAAAAAu, 0x55555555u};
    volatile uint32_t *m = out;
    uint32_t errors = 0;
    for (int p = 0; p < 4; p++) {
        for (int i = 0; i < N; i++) m[i] = pat[p];
        for (int i = 0; i < N; i++) { if (m[i] != pat[p]) errors++; m[i] = ~pat[p]; }
        for (int i = N - 1; i >= 0; i--) if (m[i] != ~pat[p]) errors++;
    }
    out[0] = errors;
}
static void gpu(void) {                       /* matrix multiply */
    for (int r = 0; r < 256; r++)
        for (int c = 0; c < 256; c++) {
            uint32_t s = 0;
            for (int k = 0; k < 256; k++) s += in[r * 256 + k] * in[k * 256 + c];
            out[r * 256 + c] = s;
        }
}
static void vpu(void) {                       /* 8-point transform (video) */
    for (int b = 0; b < N; b += 8)
        for (int k = 0; k < 8; k++) {
            uint32_t s = 0;
            for (int n = 0; n < 8; n++) {
                uint32_t v = in[b + n] & 255u;
                if (__builtin_popcount(k & n) & 1) s -= v; else s += v;
            }
            out[b + k] = s;
        }
}
static void dpu(void) {                       /* alpha blend two layers */
    for (int i = 0; i < N; i++) {
        uint32_t a = in[i] >> 24, fg = in[i] & 255u, bg = (in[i] >> 8) & 255u;
        out[i] = (fg * a + bg * (255u - a)) / 255u;
    }
}
static void isp(void) {                       /* 3x3 blur on a 256x256 frame */
    for (int y = 1; y < 255; y++)
        for (int x = 1; x < 255; x++) {
            uint32_t s = 0;
            for (int j = -1; j <= 1; j++)
                for (int i = -1; i <= 1; i++) s += in[(y + j) * 256 + x + i] & 255u;
            out[y * 256 + x] = s / 9u;
        }
}
static void tpu(void) {                       /* int8 multiply-accumulate */
    for (int i = 0; i < N; i++) {
        int32_t acc = 0;
        for (int k = 0; k < 64; k++)
            acc += (int8_t)in[(i + k) % N] * (int8_t)(in[(i + 3 * k) % N] >> 8);
        out[i] = (uint32_t)acc;
    }
}

int main(int argc, char **argv) {
    struct { const char *name; void (*fn)(void); } t[] = {
        {"cpu", cpu}, {"mem", mem}, {"gpu", gpu}, {"vpu", vpu},
        {"dpu", dpu}, {"isp", isp}, {"tpu", tpu}};
    const char *inject = argc > 2 ? argv[2] : "";
    if (argc < 2) { fprintf(stderr, "usage: workload <test> [--flip|--hang]\n"); return 2; }
    uint32_t seed = 0x12345678u;
    for (int i = 0; i < N; i++) {
        seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
        in[i] = seed;
    }
    for (unsigned n = 0; n < sizeof t / sizeof t[0]; n++) {
        if (strcmp(argv[1], t[n].name)) continue;
        if (!strcmp(inject, "--hang")) sleep(30);
        t[n].fn();
        if (!strcmp(inject, "--flip")) out[1234] ^= 1u;   /* fake silicon defect */
        uint32_t h = 2166136261u;                         /* FNV-1a signature */
        for (int i = 0; i < N; i++) { h ^= out[i]; h *= 16777619u; }
        printf("SIG=%08x\n", h);
        return 0;
    }
    fprintf(stderr, "unknown test: %s\n", argv[1]);
    return 2;
}
