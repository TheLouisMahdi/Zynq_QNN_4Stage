/* Generated audit probe: inject a completed DMA error into the supervisor. */
#define main baseline_test_main
#include "test_stage2.c"
#undef main
#include "main.c"

int main(void) {
    uint8_t packet[256];
    uint8_t visual[ZQNN_HEADER_BYTES + ZQNN_VISUAL_META_BYTES + ZQNN_INPUT_BYTES];
    size_t n;
    zqnn_accel_completion_t completion;
    zqnn_test_init(0);
    zqnn_test_connect(true);
    n = make_packet(packet, sizeof(packet), ZQNN_MSG_START_REQUEST, 1, 0, 0, 1,
                    (const uint8_t *)"{\"config_version\":1}", 20);
    assert(zqnn_net_feed(packet, n));
    drain_type(ZQNN_MSG_START_ACCEPTED, NULL);
    n = make_visual(visual, 255, zqnn_test_session_id(), 1, 1);
    assert(zqnn_net_feed(visual, n));
    memset(&completion, 0, sizeof(completion));
    completion.job_id = 1;
    completion.status = ZQNN_ACCEL_ERR_DMA;
    /* Match the runtime's take-completion state after a DMA fault. */
    memset(g_app.accel.slots, 0, sizeof(g_app.accel.slots));
    g_app.accel.state = ZQNN_ACCEL_FAULT;
    handle_completion(&completion, 2000);
    printf("supervisor_state=%s accelerator_state=%d slots=%u recovery_count=%u\n",
           state_name(g_app.state), g_app.accel.state, available_slots(), g_app.diag.recovery_count);
    return 0;
}
