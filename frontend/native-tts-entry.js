import { TextToSpeech } from "@capacitor-community/text-to-speech";
import { SpeechRecognition } from "@capacitor-community/speech-recognition";

// Keep both native plugins in one Capacitor Core runtime bundle.
window.KiranNativeTTS = TextToSpeech;
window.KiranSpeechRecognition = SpeechRecognition;
