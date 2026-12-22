FROM mongo:7.0
RUN command -v openssl && command -v mongosh && \
    install -d -o mongodb -g 10001 -m 0750 /clients/api /clients/worker
COPY --chmod=0555 start.sh /opt/kit/start.sh
COPY --chmod=0555 prepare.sh /opt/kit/prepare.sh
COPY --chmod=0444 setup.js /opt/kit/setup.js
USER mongodb:10001
ENV HOME=/tmp MONGOSH_DISABLE_TELEMETRY=1
ENTRYPOINT ["/opt/kit/start.sh"]
CMD ["run"]
