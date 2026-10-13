/* Generated audit probe; production sources are unchanged. */
#define main baseline_test_main
#include "test_stage2.c"
#undef main

int main(void) {
    uint8_t small[256];
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    size_t n;
    zqnn_test_init(0);
    zqnn_test_connect(true);
    n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST, 101, 0, 0, 1,
                    (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    drain_type(ZQNN_MSG_START_ACCEPTED, NULL);
    n = make_packet(small, sizeof(small), ZQNN_MSG_STOP_REQUEST, 102, 0, 0, 1,
                    (const uint8_t *)"{}", 2);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_STOP_COMPLETED, NULL) == 1);
    n = make_packet(small, sizeof(small), ZQNN_MSG_START_REQUEST, 103, 0, 0, 1,
                    (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(small, n));
    assert(drain_type(ZQNN_MSG_START_ACCEPTED, NULL) == 1);
    n = make_visual(visual, 255, zqnn_test_session_id(), 1, 1);
    assert(zqnn_net_feed(visual, n));
    printf("second_start_state=%s second_session_inflight=%u rejected_frames=%d\n",
           zqnn_test_state(), zqnn_test_inflight(), drain_type(ZQNN_MSG_FRAME_REJECTED, NULL));
    return 0;
}
