"""Short-lived CPU speech worker; local files only, audio over stdin."""
import io
import sys

def main():
    from faster_whisper import WhisperModel
    audio = sys.stdin.buffer.read(8*48000*4 + 1024)
    model = WhisperModel(sys.argv[1], device="cpu", compute_type="int8",
                         cpu_threads=2, num_workers=1, local_files_only=True)
    segments, _ = model.transcribe(io.BytesIO(audio), language="en", beam_size=1,
                                    vad_filter=True, condition_on_previous_text=False)
    print(" ".join(s.text.strip() for s in segments)[:500])

if __name__ == "__main__":
    main()
