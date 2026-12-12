let audioContext: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const AudioContextConstructor =
    window.AudioContext ??
    (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioContextConstructor) return null;
  audioContext ??= new AudioContextConstructor();
  if (audioContext.state === "suspended") void audioContext.resume();
  return audioContext;
}

export function playFeedbackSound(type: "valid" | "already_used" | "invalid") {
  try {
    const context = getAudioContext();
    if (!context) return;

    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const now = context.currentTime;
    oscillator.connect(gain);
    gain.connect(context.destination);

    if (type === "valid") {
      oscillator.type = "sine";
      oscillator.frequency.setValueAtTime(880, now);
      oscillator.frequency.exponentialRampToValueAtTime(1320, now + 0.08);
      gain.gain.setValueAtTime(0.25, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
      oscillator.start(now);
      oscillator.stop(now + 0.16);
    } else {
      oscillator.type = type === "already_used" ? "sawtooth" : "square";
      oscillator.frequency.setValueAtTime(type === "already_used" ? 240 : 150, now);
      if (type === "already_used") oscillator.frequency.setValueAtTime(160, now + 0.12);
      gain.gain.setValueAtTime(0.25, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + (type === "already_used" ? 0.3 : 0.25));
      oscillator.start(now);
      oscillator.stop(now + (type === "already_used" ? 0.3 : 0.25));
    }
  } catch (error) {
    console.warn("Optional scan feedback sound could not play.", error);
  }
}
