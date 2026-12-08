# optimized-gpio-runtime Specification

## Purpose

Reduce hardware polling overhead while preserving the existing GPIO, stream and
MQTT behavior relied upon by the cupboard door contacts and Home Assistant.

## Requirements

### Requirement: Same-interval MCP23017 inputs are read as one snapshot
Inputs on one MCP23017 instance with the same `poll_interval` SHALL be read from
one 16-bit GPIO register snapshot per cycle, and each input SHALL retain its own
inversion, change detection, initial publication and payload behavior.

#### Scenario: Three cupboard contacts share a polling cycle
- **WHEN** pins 4, 6 and 14 use the default 0.1-second interval
- **THEN** one register read returns all three values and each configured input
  publishes its own initial state and subsequent changes on its existing topic

### Requirement: Non-batch polling behavior remains intact
Inputs with different intervals, interrupt-driven inputs and GPIO modules without
batch support SHALL retain their original independent polling paths.

#### Scenario: An input cannot safely share a batch
- **WHEN** an input has a different interval, uses interrupts or belongs to a
  module without batch support
- **THEN** it is polled through the pre-existing per-input mechanism

### Requirement: Hardware access is serialized
Each MCP23017 instance and each stream SHALL use one executor worker so polling,
output read-modify-write operations and stream reconnects cannot run concurrently
against the same device instance.

#### Scenario: Polling coincides with an output or reconnect
- **WHEN** two operations target the same hardware instance
- **THEN** they execute serially through its executor

### Requirement: Stream direction flags control work independently
Every stream SHALL honor its normalized `read` and `write` flags independently;
both flags SHALL default to true for compatibility.

#### Scenario: A stream is read-only
- **WHEN** `read` is true and `write` is false
- **THEN** incoming data is polled but no output queue, output loop or `/send`
  subscription is created

#### Scenario: A stream is write-only
- **WHEN** `read` is false and `write` is true
- **THEN** the output queue and `/send` subscription exist but no polling task is
  created

#### Scenario: Both stream directions are disabled
- **WHEN** both flags are false
- **THEN** no poller, output loop, output queue or `/send` subscription is created
