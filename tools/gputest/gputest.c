/* Quick GPU test for the iBook G3 clamshell (Rage Mobility, Tiger 10.4).
 * 1. Lists every OpenGL renderer the system offers for the main display (accelerated or not, VRAM).
 * 2. Takes the screen full-screen for ~6 s: animated colour bars + spinning triangle.
 *    Reports frames/s and which renderer actually drew it, then reads pixels back to check colour.
 * The screen is always released on exit, Ctrl-C, or after 30 s (alarm).
 * Usage: ./gputest [seconds]
 * Build on the iBook (Tiger, Xcode 2.x):
 *   cc -O2 -o gputest gputest.c -framework OpenGL -framework ApplicationServices -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <math.h>
#include <string.h>
#include <sys/time.h>
#include <ApplicationServices/ApplicationServices.h>
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl.h>

static CGLContextObj ctx;
static int W, H;
static unsigned char *offbuf;   /* software path: GL draws here, we copy it to the framebuffer */
static CGDirectDisplayID disp;

static double now(void) { struct timeval tv; gettimeofday(&tv, NULL); return tv.tv_sec + tv.tv_usec / 1e6; }
static void release_display(void) {
    if (ctx) { CGLSetCurrentContext(NULL); CGLClearDrawable(ctx); CGLDestroyContext(ctx); ctx = NULL; }
    CGReleaseAllDisplays();
}
static void on_signal(int s) { (void)s; release_display(); _exit(2); }

static void list_renderers(CGDirectDisplayID d) {
    CGLRendererInfoObj ri; GLint n = 0;
    if (CGLQueryRendererInfo(CGDisplayIDToOpenGLDisplayMask(d), &ri, &n)) { printf("CGLQueryRendererInfo failed\n"); return; }
    printf("OpenGL renderers for the main display: %d\n", (int)n);
    for (GLint i = 0; i < n; i++) {
        GLint id = 0, acc = 0, vram = 0, win = 0, fs = 0;
        CGLDescribeRenderer(ri, i, kCGLRPRendererID, &id);
        CGLDescribeRenderer(ri, i, kCGLRPAccelerated, &acc);
        CGLDescribeRenderer(ri, i, kCGLRPVideoMemory, &vram);
        CGLDescribeRenderer(ri, i, kCGLRPWindow, &win);
        CGLDescribeRenderer(ri, i, kCGLRPFullScreen, &fs);
        printf("  #%d id 0x%08x  accelerated=%s  vram=%d KB  window=%d fullscreen=%d\n",
               (int)i, (unsigned)id, acc ? "YES" : "no", (int)(vram / 1024), (int)win, (int)fs);
    }
    CGLDestroyRendererInfo(ri);
}

static int setup(CGDirectDisplayID d, int want_accel) {
    CGLPixelFormatAttribute a[16]; int k = 0;
    a[k++] = kCGLPFAFullScreen; a[k++] = kCGLPFADoubleBuffer;
    if (want_accel) { a[k++] = kCGLPFAAccelerated; a[k++] = kCGLPFANoRecovery; }
    a[k++] = kCGLPFADisplayMask; a[k++] = (CGLPixelFormatAttribute)CGDisplayIDToOpenGLDisplayMask(d);
    a[k++] = (CGLPixelFormatAttribute)0;
    CGLPixelFormatObj pf = NULL; GLint npf = 0;
    if (CGLChoosePixelFormat(a, &pf, &npf) || !pf) return 0;
    CGLError e = CGLCreateContext(pf, NULL, &ctx);
    CGLDestroyPixelFormat(pf);
    if (e) return 0;
    CGLSetCurrentContext(ctx);
    if (CGLSetFullScreen(ctx)) { CGLSetCurrentContext(NULL); CGLDestroyContext(ctx); ctx = NULL; return 0; }
    return 1;
}

/* No full-screen renderer (Tiger's software renderers can't do full screen): render off-screen and
 * copy each frame into the captured display's framebuffer ourselves. */
static int setup_offscreen(void) {
    CGLPixelFormatAttribute a[] = { kCGLPFAOffScreen, kCGLPFAColorSize, (CGLPixelFormatAttribute)32, (CGLPixelFormatAttribute)0 };
    CGLPixelFormatObj pf = NULL; GLint npf = 0;
    if (CGLChoosePixelFormat(a, &pf, &npf) || !pf) return 0;
    CGLError e = CGLCreateContext(pf, NULL, &ctx);
    CGLDestroyPixelFormat(pf);
    if (e) return 0;
    offbuf = malloc((size_t)W * H * 4);
    CGLSetCurrentContext(ctx);
    return CGLSetOffScreen(ctx, W, H, W * 4, offbuf) == 0;
}
static void present(void) {
    if (!offbuf) { CGLFlushDrawable(ctx); return; }
    glFinish();
    unsigned char *fb = CGDisplayBaseAddress(disp);
    size_t rb = CGDisplayBytesPerRow(disp);
    if (!fb || CGDisplayBitsPerPixel(disp) != 32) return;
    for (int y = 0; y < H; y++)   /* off-screen buffer is bottom-up */
        memcpy(fb + (size_t)y * rb, offbuf + (size_t)(H - 1 - y) * W * 4, (size_t)W * 4);
}

int main(int argc, char **argv) {
    double secs = argc > 1 ? atof(argv[1]) : 6.0;
    if (secs <= 0 || secs > 20) secs = 6.0;
    setvbuf(stdout, NULL, _IONBF, 0);
    CGDirectDisplayID d = CGMainDisplayID(); disp = d;
    W = (int)CGDisplayPixelsWide(d); H = (int)CGDisplayPixelsHigh(d);
    printf("display %dx%d, %d bpp\n", (int)CGDisplayPixelsWide(d), (int)CGDisplayPixelsHigh(d), (int)CGDisplayBitsPerPixel(d));
    list_renderers(d);

    if (CGDisplayCapture(d) != kCGErrorSuccess) { printf("can't capture display (run from the logged-in GUI user)\n"); return 1; }
    atexit(release_display);
    signal(SIGINT, on_signal); signal(SIGTERM, on_signal); signal(SIGALRM, on_signal); signal(SIGHUP, on_signal);
    alarm(30);

    int accel = setup(d, 1);
    int fs = accel || setup(d, 0);
    if (!fs && !setup_offscreen()) { printf("no GL context at all\n"); return 1; }
    const char *rend = (const char *)glGetString(GL_RENDERER);
    printf("context: %s  (%s)\n", rend, accel ? "hardware-accelerated full screen" :
           fs ? "unaccelerated full screen" : "NO full-screen renderer: software off-screen, copied to VRAM by CPU");
    printf("GL_VENDOR %s  GL_VERSION %s\n", glGetString(GL_VENDOR), glGetString(GL_VERSION));

    GLint one = 1; CGLSetParameter(ctx, kCGLCPSwapInterval, &one);
    glViewport(0, 0, W, H);
    glMatrixMode(GL_PROJECTION); glLoadIdentity(); glOrtho(0, W, H, 0, -1, 1);
    glMatrixMode(GL_MODELVIEW); glLoadIdentity();
    glDisable(GL_DEPTH_TEST); glDisable(GL_DITHER);

    static const float bars[8][3] = {{1,1,1},{1,1,0},{0,1,1},{0,1,0},{1,0,1},{1,0,0},{0,0,1},{0,0,0}};
    int frames = 0; double t0 = now(), t;
    while ((t = now() - t0) < secs) {
        int shift = (int)(t * 120) % W;
        glClear(GL_COLOR_BUFFER_BIT);
        glBegin(GL_QUADS);
        for (int i = 0; i < 8; i++) {
            float x0 = (float)((i * W / 8 + shift) % W), w = (float)(W / 8);
            for (int p = 0; p < 2; p++) {   /* wrap-around copy */
                float x = x0 - p * W;
                glColor3fv(bars[i]);
                glVertex2f(x, 0); glVertex2f(x + w, 0); glVertex2f(x + w, H * 0.6f); glVertex2f(x, H * 0.6f);
            }
        }
        glEnd();
        glPushMatrix();
        glTranslatef(W / 2.0f, H * 0.8f, 0); glRotatef((float)(t * 90), 0, 0, 1);
        glBegin(GL_TRIANGLES);
        glColor3f(1, 0, 0); glVertex2f(0, -H * 0.15f);
        glColor3f(0, 1, 0); glVertex2f(H * 0.13f, H * 0.075f);
        glColor3f(0, 0, 1); glVertex2f(-H * 0.13f, H * 0.075f);
        glEnd();
        glPopMatrix();
        present();
        frames++;
    }
    double el = now() - t0;

    /* readback check: static frame, white bar at x<W/8, black at the last bar */
    glClear(GL_COLOR_BUFFER_BIT);
    glBegin(GL_QUADS);
    for (int i = 0; i < 8; i++) { float x = (float)(i * W / 8), w = (float)(W / 8);
        glColor3fv(bars[i]); glVertex2f(x, 0); glVertex2f(x + w, 0); glVertex2f(x + w, H); glVertex2f(x, H); }
    glEnd(); glFinish();
    int bad = 0;
    for (int i = 0; i < 8; i++) {
        unsigned char px[4] = {0};
        glReadPixels(i * W / 8 + W / 16, H / 2, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, px);
        for (int c = 0; c < 3; c++) if (abs(px[c] - (int)(bars[i][c] * 255)) > 16) bad = 1;
    }
    release_display();
    printf("drew %d frames in %.1f s = %.1f fps at %dx%d\n", frames, el, frames / el, W, H);
    printf("colour readback: %s\n", bad ? "MISMATCH" : "OK (8 bars)");
    return 0;
}
