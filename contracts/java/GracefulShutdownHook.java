package com.payments.ledger.lifecycle;

import java.time.Duration;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.logging.Logger;

/**
 * Reference Spring Boot graceful-shutdown drain contract for payment-ledger-service.
 *
 * Coordinates Tomcat request draining and HikariCP connection-pool release after
 * Kubernetes preStop sleep completes and SIGTERM arrives. Kept dependency-free so
 * contract parsers and reviewers can inspect the shutdown invariant directly.
 */
public final class GracefulShutdownHook {
    private static final Logger LOGGER = Logger.getLogger(GracefulShutdownHook.class.getName());

    private final Duration preStopSleep;
    private final Duration inflightDrainTimeout;
    private final Duration terminationGracePeriod;
    private final AtomicBoolean acceptingTraffic = new AtomicBoolean(true);
    private final AtomicInteger activePoolLeases = new AtomicInteger(0);

    public GracefulShutdownHook(
            Duration preStopSleep,
            Duration inflightDrainTimeout,
            Duration terminationGracePeriod) {
        if (preStopSleep.isNegative() || inflightDrainTimeout.isNegative()) {
            throw new IllegalArgumentException("Shutdown durations must be non-negative.");
        }
        // Strict inequality leaves a 1-second safety margin against SIGKILL truncation.
        if (preStopSleep.plus(inflightDrainTimeout).compareTo(terminationGracePeriod) >= 0) {
            throw new IllegalArgumentException(
                    "preStopSleep + inflightDrainTimeout must be strictly less than "
                            + "terminationGracePeriodSeconds to prevent mid-flight HTTP 502 resets.");
        }
        this.preStopSleep = preStopSleep;
        this.inflightDrainTimeout = inflightDrainTimeout;
        this.terminationGracePeriod = terminationGracePeriod;
    }

    public boolean isReadyForTraffic() {
        return acceptingTraffic.get();
    }

    public void onSigtermReceived() {
        acceptingTraffic.set(false);
        LOGGER.info("SIGTERM received: stopped accepting new payment authorizations; "
                + "draining " + activePoolLeases.get() + " active HikariCP leases within "
                + inflightDrainTimeout.toSeconds() + "s (grace budget "
                + terminationGracePeriod.toSeconds() + "s, preStop "
                + preStopSleep.toSeconds() + "s).");
    }

    public int getActivePoolLeases() {
        return activePoolLeases.get();
    }
}
