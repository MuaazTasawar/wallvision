/** Why there are no vital signs, by `vital_signs_status` of the API. */
const REASONS = {
  no_target: 'There is no target to measure.',
  target_moving: 'The target is moving. Chest motion can only be measured on a person at rest.',
  capture_too_short: 'The capture is too short. At least 10 seconds of frames are needed.',
  frame_rate_too_low: 'The frame rate is too low. At least 8 frames per second are needed.',
  weak_signal: 'The reflection is too unsteady to follow the chest.',
  phase_ambiguous: 'The chest moves too far between two frames. Record at a higher frame rate.',
  not_detected: 'A target is there, but nothing about it looks like breathing.',
}

export function explainStatus(status) {
  return REASONS[status] ?? 'Vital signs are not available.'
}
