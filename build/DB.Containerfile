# The entrypoint only needs gosu when launched as root. Start as postgres instead.
FROM docker.io/library/postgres@sha256:b9b4c4309aca6f72bd8a820ebfd61a03fe45a1362d54c79e79aa11145ecf1fd1
RUN test "$(id -u postgres):$(id -g postgres)" = 70:70 && rm /usr/local/bin/gosu
USER 70:70
