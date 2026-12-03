#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "libavcodec/avcodec.h"
#include "libavutil/mem.h"

void av_poc_phase_open(void);
void av_poc_phase_first_frame(void);
void av_poc_phase_flush(void);
void av_poc_phase_end(void);

static void check(int condition, const char *message)
{
    if (!condition) {
        fprintf(stderr, "decode error: %s\n", message);
        exit(1);
    }
}

static void drain(AVCodecContext *decoder, AVFrame *frame, FILE *out, int *frames)
{
    int rc;
    while ((rc = avcodec_receive_frame(decoder, frame)) >= 0) {
        if (!*frames)
            av_poc_phase_first_frame();
        check(frame->format == AV_PIX_FMT_YUV420P &&
              frame->width == 176 && frame->height == 144, "unexpected output format");
        for (int plane = 0; plane < 3; ++plane) {
            int width = plane ? frame->width / 2 : frame->width;
            int height = plane ? frame->height / 2 : frame->height;
            for (int row = 0; row < height; ++row)
                check(fwrite(frame->data[plane] + row * frame->linesize[plane],
                             1, width, out) == (size_t)width, "frame output");
        }
        ++*frames;
        av_frame_unref(frame);
    }
    check(rc == AVERROR(EAGAIN) || rc == AVERROR_EOF, "receive frame");
}

int main(int argc, char **argv)
{
    check(argc == 4 && (!strcmp(argv[3], "1") || !strcmp(argv[3], "2")),
          "usage: decode_poc <annex-b-input> <i420-output> <1|2>");
    const int threads = argv[3][0] - '0';
    FILE *input = fopen(argv[1], "rb");
    FILE *out = fopen(argv[2], "wb");
    check(input && out && fseek(input, 0, SEEK_END) == 0, "input/output open");
    long length = ftell(input);
    check(length > 0 && length < 1024 * 1024 && fseek(input, 0, SEEK_SET) == 0,
          "bounded fixture length");
    uint8_t *data = av_mallocz(length + AV_INPUT_BUFFER_PADDING_SIZE);
    check(data && fread(data, 1, length, input) == (size_t)length, "input read");
    check(fclose(input) == 0, "input close");

    Dl_info lib, marker;
    check(dladdr((void *)avcodec_receive_frame, &lib) &&
          dladdr((void *)av_poc_phase_open, &marker) &&
          lib.dli_fbase == marker.dli_fbase, "decoder and phase marker DSO");
    printf("libavcodec=%s\n", lib.dli_fname);
    av_poc_phase_open();
    const AVCodec *codec = avcodec_find_decoder(AV_CODEC_ID_H264);
    AVCodecContext *decoder = avcodec_alloc_context3(codec);
    AVCodecParserContext *parser = av_parser_init(AV_CODEC_ID_H264);
    AVFrame *frame = av_frame_alloc();
    check(codec && decoder && parser && frame, "decoder allocations");
    decoder->thread_count = threads;
    decoder->thread_type = FF_THREAD_FRAME;
    decoder->flags |= AV_CODEC_FLAG_BITEXACT;
    check(avcodec_open2(decoder, codec, NULL) == 0, "decoder open");
    int frames = 0;
    int pos = 0;
    while (pos < length) {
        AVPacket packet = {0};
        int used = av_parser_parse2(parser, decoder, &packet.data, &packet.size,
                                    data + pos, length - pos,
                                    AV_NOPTS_VALUE, AV_NOPTS_VALUE, pos);
        check(used >= 0 && (used || packet.size), "progress parsing Annex B");
        pos += used;
        if (packet.size) {
            check(avcodec_send_packet(decoder, &packet) == 0, "send parsed packet");
            drain(decoder, frame, out, &frames);
        }
    }

    av_poc_phase_flush();
    AVPacket packet = {0};
    check(av_parser_parse2(parser, decoder, &packet.data, &packet.size,
                           NULL, 0, AV_NOPTS_VALUE, AV_NOPTS_VALUE, pos) >= 0,
          "flush parser");
    if (packet.size) {
        check(avcodec_send_packet(decoder, &packet) == 0, "send last parsed packet");
        drain(decoder, frame, out, &frames);
    }
    check(avcodec_send_packet(decoder, NULL) == 0, "flush decoder");
    drain(decoder, frame, out, &frames);
    printf("frames=%d requested_threads=%d active_thread_type=%d\n",
           frames, threads, decoder->active_thread_type);
    check(fclose(out) == 0, "frame output close");
    av_frame_free(&frame);
    av_parser_close(parser);
    avcodec_free_context(&decoder);
    av_free(data);
    av_poc_phase_end();
    return 0;
}
