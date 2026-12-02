/* 真實 C 客體：在 L5 監督 + sandbox 下執行，寫入 /tmp（passthrough 前綴）。
 * 測試用：tests/l5/test_translator.py 會編譯此檔並透過 L5Supervisor 執行。
 *
 * 選用 open/write/close 而非 stdio，讓 syscall 面最小且可預期。
 */
#include <fcntl.h>
#include <unistd.h>
#include <string.h>

int main(void) {
    const char *msg = "hello from C guest";
    int fd = open("/tmp/l5test.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) {
        return 1;
    }
    ssize_t n = write(fd, msg, strlen(msg));
    if (close(fd) != 0) {
        return 2;
    }
    return n == (ssize_t)strlen(msg) ? 0 : 3;
}
