FROM alpine:3.20

# The published Rattle artifact currently targets x86-64 Linux. On ARM hosts,
# qemu-x86_64 with an explicit max CPU exposes the AVX2 instructions used by
# the artifact. On x86 hosts this remains a small compatible runtime image.
RUN apk add --no-cache qemu-x86_64
COPY entrypoint.sh /entrypoint.sh
RUN chmod 0555 /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
