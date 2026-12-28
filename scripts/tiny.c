#include "tinyasr.h"
#include <stdio.h>
#include <sys/resource.h>
#include <time.h>
static double now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec / 1e9;
}
static void drain(tinyasr_file *f) {
  const char *s;
  while ((s = tinyasr_file_next(f)))
    puts(s);
}
int main(void) {
  char err[512] = {0};
  double start = now();
  tinyasr_models *m =
      tinyasr_load_file("model.tzf", "vad.onnx", err, sizeof err);
  if (!m) {
    fprintf(stderr, "%s\n", err);
    return 1;
  }
  tinyasr_set_threads(m, 4);
  fprintf(stderr, "load %.6f\n", now() - start);
  uint32_t n;
  float buf[16000];
  while (fread(&n, 4, 1, stdin)) {
    double io = 0;
    start = now();
    tinyasr_file *f = tinyasr_file_new(m, "ru", 4, err, sizeof err);
    if (!f) {
      fprintf(stderr, "%s\n", err);
      return 2;
    }
    while (n) {
      unsigned len = n > 16000 ? 16000 : n;
      double a = now();
      if (fread(buf, 4, len, stdin) != len)
        return 3;
      io += now() - a;
      tinyasr_file_push(f, buf, len);
      drain(f);
      n -= len;
    }
    tinyasr_file_finish(f);
    drain(f);
    tinyasr_file_free(f);
    struct rusage r;
    getrusage(RUSAGE_SELF, &r);
    printf("# %.6f %ld\n", now() - start - io, r.ru_maxrss);
    fflush(stdout);
  }
  tinyasr_free(m);
}
