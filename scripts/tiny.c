/*
 * Feed length-prefixed float32 PCM on stdin, print word JSON and "# seconds rss".
 * Build with -DTINYASR_HINTS and the server engine library to pass a UTF-8
 * hotword file in argv[1] and an optional score in argv[2].
 */
#include "tinyasr.h"
#include <stdio.h>
#include <stdlib.h>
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
#ifdef TINYASR_HINTS
static char *read_phrases(const char *path) {
  FILE *f = fopen(path, "rb");
  if (!f) return NULL;
  if (fseek(f, 0, SEEK_END)) return NULL;
  long size = ftell(f);
  if (size < 0 || fseek(f, 0, SEEK_SET)) return NULL;
  char *text = malloc((size_t)size + 1);
  if (!text) return NULL;
  size_t got = fread(text, 1, (size_t)size, f);
  fclose(f);
  if (got != (size_t)size) { free(text); return NULL; }
  text[size] = 0;
  return text;
}
#endif

int main(int argc, char **argv) {
  char err[512] = {0};
#ifdef TINYASR_HINTS
  char *phrases = argc > 1 ? read_phrases(argv[1]) : NULL;
  float score = argc > 2 ? (float)atof(argv[2]) : 0.0f;
  if (argc > 1 && !phrases) {
    fprintf(stderr, "cannot read phrases\n");
    return 1;
  }
#else
  if (argc != 1) return 1;
#endif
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
#ifdef TINYASR_HINTS
    if (phrases) tinyasr_file_set_phrases(f, phrases, score);
#endif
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
#ifdef TINYASR_HINTS
  free(phrases);
#endif
}
