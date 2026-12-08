#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include <unistd.h>

#if defined(BENCH_PNG)
#include <png.h>
#elif defined(BENCH_JSON)
#include <json-c/json.h>
#elif defined(BENCH_WEBP)
#include <webp/encode.h>
#include <webp/decode.h>
#else
#error Select one benchmark library
#endif

static uint64_t ns(struct timespec t) { return (uint64_t)t.tv_sec*1000000000ULL+t.tv_nsec; }
static uint64_t checksum(const uint8_t *p, size_t n) {
  uint64_t h=1469598103934665603ULL;
  for (size_t i=0;i<n;i++) h=(h^p[i])*1099511628211ULL;
  return h;
}
static void fill(uint8_t *p, int width, int height) {
  for (int y=0;y<height;y++) for (int x=0;x<width;x++) {
    size_t i=((size_t)y*width+x)*3;
    p[i]=(x*17+y*7)&255; p[i+1]=(x*3^y*11)&255; p[i+2]=(x*y+29)&255;
  }
}

int main(int argc, char **argv) {
  if (argc<2 || argc>3) { fprintf(stderr,"usage: %s iterations [hold_seconds]\n",argv[0]); return 2; }
  int loops=atoi(argv[1]), hold=argc==3?atoi(argv[2]):0;
  if (loops<1 || loops>1000 || hold<0 || hold>10) return 2;
  alarm(60);
  struct timespec begin,end;
  struct rusage before,after;
  uint64_t result=0;
  getrusage(RUSAGE_SELF,&before); clock_gettime(CLOCK_MONOTONIC,&begin);
#if defined(BENCH_JSON)
  char *input=malloc(1024*1024);
  if(!input) return 3;
  size_t pos=0;
  pos+=snprintf(input+pos,1024*1024-pos,"[\n");
  for (int j=0;j<5000;j++) pos+=snprintf(input+pos,1024*1024-pos,
      "%s{\"id\":%d,\"name\":\"row-%d\",\"value\":%d}",j?",":"",j,j,j*17);
  pos+=snprintf(input+pos,1024*1024-pos,"]");
  for(int i=0;i<loops;i++) {
    struct json_object *obj=json_tokener_parse(input);
    if(!obj || json_object_array_length(obj)!=5000) return 4;
    struct json_object *last=json_object_array_get_idx(obj,4999);
    struct json_object *value=NULL;
    if(!json_object_object_get_ex(last,"value",&value) || json_object_get_int(value)!=4999*17) return 4;
    result+=json_object_array_length(obj)+json_object_get_int(value);
    json_object_put(obj);
  }
  free(input);
#else
  const int width=512,height=512;
  size_t bytes=(size_t)width*height*3;
  uint8_t *rgb=malloc(bytes), *decoded=malloc(bytes);
  if(!rgb || !decoded) return 3;
  fill(rgb,width,height);
  uint64_t expected=checksum(rgb,bytes);
  for(int i=0;i<loops;i++) {
#if defined(BENCH_PNG)
    png_image image={0}; image.version=PNG_IMAGE_VERSION;
    image.width=width; image.height=height; image.format=PNG_FORMAT_RGB;
    size_t png_bytes=0;
    if(!png_image_write_to_memory(&image,NULL,&png_bytes,0,rgb,0,NULL)) return 4;
    uint8_t *encoded=malloc(png_bytes);
    if(!encoded || !png_image_write_to_memory(&image,encoded,&png_bytes,0,rgb,0,NULL)) return 4;
    png_image read={0}; read.version=PNG_IMAGE_VERSION;
    if(!png_image_begin_read_from_memory(&read,encoded,png_bytes)) return 4;
    read.format=PNG_FORMAT_RGB;
    if(!png_image_finish_read(&read,NULL,decoded,0,NULL)) return 4;
    png_image_free(&read); free(encoded);
#elif defined(BENCH_WEBP)
    uint8_t *encoded=NULL;
    size_t webp_bytes=WebPEncodeLosslessRGB(rgb,width,height,width*3,&encoded);
    if(!encoded || !webp_bytes) return 4;
    int decoded_width=0,decoded_height=0;
    if(!WebPDecodeRGBInto(encoded,webp_bytes,decoded,bytes,width*3)) return 4;
    WebPFree(encoded);
#endif
    if(checksum(decoded,bytes)!=expected) return 5;
    result+=expected;
  }
  free(rgb); free(decoded);
#endif
  clock_gettime(CLOCK_MONOTONIC,&end); getrusage(RUSAGE_SELF,&after);
  printf("{\"iterations\":%d,\"wall_ns\":%llu,\"user_us\":%llu,\"sys_us\":%llu,\"minor_faults\":%ld,\"major_faults\":%ld,\"maxrss_kib\":%ld,\"checksum\":%llu}\n",
      loops,(unsigned long long)(ns(end)-ns(begin)),
      (unsigned long long)((after.ru_utime.tv_sec-before.ru_utime.tv_sec)*1000000LL+after.ru_utime.tv_usec-before.ru_utime.tv_usec),
      (unsigned long long)((after.ru_stime.tv_sec-before.ru_stime.tv_sec)*1000000LL+after.ru_stime.tv_usec-before.ru_stime.tv_usec),
      after.ru_minflt-before.ru_minflt,after.ru_majflt-before.ru_majflt,after.ru_maxrss,(unsigned long long)result);
  fflush(stdout);
  if(hold) sleep((unsigned)hold);
  return 0;
}
