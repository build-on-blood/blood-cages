/* call_spend_cap.c - load the spend-cap-guard Blood cage at runtime with dlopen/dlsym
 * and call its C ABI exports directly from C.
 *
 * Build and run: sh examples/c-caller/run.sh   (from the repository root)
 *
 * The program resolves every symbol with dlsym, registers the calling thread with
 * blood_thread_enter(), checks each returned value against the expected decision
 * code, exercises the NULL-slice trap firewall, and exits 0 only if every check
 * passes. It prints no absolute paths.
 */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

enum { ALLOW = 0, DENY_ZERO_AMOUNT = 1, DENY_OVER_CAP = 2, DENY_OVERFLOW = 3, DENY_ZERO_CAP = 4, DENY_TOO_MANY = 5 };
#define U64_MAX_VALUE UINT64_MAX

typedef int32_t (*thread_enter_fn)(void);
typedef void (*thread_leave_fn)(void);
typedef int32_t (*trap_code_fn)(void);
typedef const char *(*trap_msg_fn)(void);
typedef uint32_t (*spend_check_fn)(uint64_t, uint64_t, uint64_t);
typedef uint32_t (*spend_batch_check_fn)(const uint64_t *, size_t, uint64_t, uint64_t);
typedef uint64_t (*spend_remaining_fn)(uint64_t, uint64_t);

static int checks = 0;
static int failures = 0;

static void expect_u64(const char *label, uint64_t got, uint64_t want) {
    int ok = got == want;
    checks++;
    if (!ok) failures++;
    printf("%s %s: got %" PRIu64 " want %" PRIu64 "\n", ok ? "ok  " : "FAIL", label, got, want);
}

static void *need_sym(void *handle, const char *name) {
    dlerror();
    void *sym = dlsym(handle, name);
    const char *err = dlerror();
    if (err != NULL || sym == NULL) {
        fprintf(stderr, "FAIL dlsym %s: %s\n", name, err ? err : "not found");
        exit(1);
    }
    printf("ok   dlsym %s\n", name);
    return sym;
}

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1] : "cages/spend-cap-guard/dist/libspend_cap_guard.so";

    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (handle == NULL) {
        fprintf(stderr, "FAIL dlopen %s: %s\n", path, dlerror());
        return 1;
    }
    printf("ok   dlopen %s\n", path);

    thread_enter_fn blood_thread_enter = (thread_enter_fn)need_sym(handle, "blood_thread_enter");
    thread_leave_fn blood_thread_leave = (thread_leave_fn)need_sym(handle, "blood_thread_leave");
    trap_code_fn blood_last_trap_code = (trap_code_fn)need_sym(handle, "blood_last_trap_code");
    trap_msg_fn blood_last_trap_msg = (trap_msg_fn)need_sym(handle, "blood_last_trap_msg");
    spend_check_fn bob_spend_check = (spend_check_fn)need_sym(handle, "bob_spend_check");
    spend_batch_check_fn bob_spend_batch_check = (spend_batch_check_fn)need_sym(handle, "bob_spend_batch_check");
    spend_remaining_fn bob_spend_remaining = (spend_remaining_fn)need_sym(handle, "bob_spend_remaining");

    int32_t enter = blood_thread_enter();
    expect_u64("blood_thread_enter()", (uint64_t)(int64_t)enter, 0);

    /* bob_spend_check(amount, already_spent, cap) */
    expect_u64("bob_spend_check(250, 500, 1000) allow", bob_spend_check(250, 500, 1000), ALLOW);
    expect_u64("bob_spend_check(500, 500, 1000) lands on cap", bob_spend_check(500, 500, 1000), ALLOW);
    expect_u64("bob_spend_check(501, 500, 1000) over cap", bob_spend_check(501, 500, 1000), DENY_OVER_CAP);
    expect_u64("bob_spend_check(0, 0, 1000) zero amount", bob_spend_check(0, 0, 1000), DENY_ZERO_AMOUNT);
    expect_u64("bob_spend_check(1, 0, 0) zero cap", bob_spend_check(1, 0, 0), DENY_ZERO_CAP);
    expect_u64("bob_spend_check(1, 2000, 1000) already over cap", bob_spend_check(1, 2000, 1000), DENY_OVER_CAP);
    expect_u64("bob_spend_check(10, U64_MAX-5, U64_MAX) overflow", bob_spend_check(10, U64_MAX_VALUE - 5, U64_MAX_VALUE), DENY_OVERFLOW);
    expect_u64("bob_spend_check(U64_MAX, 0, U64_MAX) allow at max", bob_spend_check(U64_MAX_VALUE, 0, U64_MAX_VALUE), ALLOW);

    /* Exhaustive small grid against an independent C reference (same grid as the Python tests). */
    int grid = 0;
    int grid_mismatch = 0;
    for (uint64_t cap = 0; cap < 12; cap++) {
        for (uint64_t spent = 0; spent < 14; spent++) {
            for (uint64_t amount = 0; amount < 14; amount++) {
                uint32_t want;
                if (cap == 0) want = DENY_ZERO_CAP;
                else if (amount == 0) want = DENY_ZERO_AMOUNT;
                else if (spent > cap) want = DENY_OVER_CAP;
                else if (spent + amount > U64_MAX_VALUE) want = DENY_OVERFLOW;
                else if (spent + amount > cap) want = DENY_OVER_CAP;
                else want = ALLOW;
                if (bob_spend_check(amount, spent, cap) != want) grid_mismatch++;
                grid++;
            }
        }
    }
    checks++;
    if (grid_mismatch != 0) failures++;
    printf("%s grid reference comparison: %d cases, %d mismatches\n", grid_mismatch == 0 ? "ok  " : "FAIL", grid, grid_mismatch);

    /* bob_spend_batch_check(amounts_ptr, amounts_len, already_spent, cap) */
    const uint64_t ok_batch[] = {100, 200, 300};
    const uint64_t over_batch[] = {100, 200, 301};
    const uint64_t zero_batch[] = {100, 0, 1};
    const uint64_t overflow_batch[] = {U64_MAX_VALUE, 1};
    expect_u64("bob_spend_batch_check([100,200,300], 400, 1000) allow", bob_spend_batch_check(ok_batch, 3, 400, 1000), ALLOW);
    expect_u64("bob_spend_batch_check([100,200,301], 400, 1000) over cap", bob_spend_batch_check(over_batch, 3, 400, 1000), DENY_OVER_CAP);
    expect_u64("bob_spend_batch_check([100,0,1], 0, 1000) zero amount", bob_spend_batch_check(zero_batch, 3, 0, 1000), DENY_ZERO_AMOUNT);
    expect_u64("bob_spend_batch_check([], 0, 1) empty batch allow", bob_spend_batch_check(NULL, 0, 0, 1), ALLOW);
    expect_u64("bob_spend_batch_check([], 0, 0) empty batch zero cap", bob_spend_batch_check(NULL, 0, 0, 0), DENY_ZERO_CAP);
    expect_u64("bob_spend_batch_check([U64_MAX,1], 0, U64_MAX) overflow", bob_spend_batch_check(overflow_batch, 2, 0, U64_MAX_VALUE), DENY_OVERFLOW);

    /* bob_spend_remaining(already_spent, cap) */
    expect_u64("bob_spend_remaining(400, 1000)", bob_spend_remaining(400, 1000), 600);
    expect_u64("bob_spend_remaining(1000, 1000)", bob_spend_remaining(1000, 1000), 0);
    expect_u64("bob_spend_remaining(1500, 1000) saturates", bob_spend_remaining(1500, 1000), 0);

    /* Trap firewall: NULL batch pointer with non-zero length must trap, then a valid call recovers. */
    (void)bob_spend_batch_check(NULL, 4, 0, 100);
    int32_t trap = blood_last_trap_code();
    checks++;
    if (trap == 0) failures++;
    printf("%s NULL slice trap: trap_code=%d msg=\"%s\"\n", trap != 0 ? "ok  " : "FAIL", trap, blood_last_trap_msg());
    uint32_t after = bob_spend_check(1, 0, 10);
    int32_t recovered = blood_last_trap_code();
    checks++;
    if (!(after == ALLOW && recovered == 0)) failures++;
    printf("%s recovery after trap: bob_spend_check(1, 0, 10)=%u trap_code=%d\n",
           (after == ALLOW && recovered == 0) ? "ok  " : "FAIL", after, recovered);

    blood_thread_leave();
    dlclose(handle);

    printf("%s c-caller: %d/%d checks passed (grid=%d, null_trap=%d, recovery_trap=%d)\n",
           failures == 0 ? "PASS" : "FAIL", checks - failures, checks, grid, trap, recovered);
    return failures == 0 ? 0 : 1;
}
