// Where the speech models come from: fixed versions, checked after the download.
export const MODELS = {
  "en": {
    "files": [
      {
        "url": "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/resolve/572aaf4e2e0c603c3fc2a574d096e755a178faa1/encoder.onnx",
        "size": 70092599,
        "sha": "d4881c57449d581e0770fd53fa66c2fdc6cd167d92ece7c715e603defc96d9d4"
      },
      {
        "url": "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/resolve/572aaf4e2e0c603c3fc2a574d096e755a178faa1/decoder.onnx",
        "size": 617488,
        "sha": "455ba38466fce8d5a57e7db68a323b684079ca4d9e1dd93a740d9b2429aae3b1"
      },
      {
        "url": "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/resolve/572aaf4e2e0c603c3fc2a574d096e755a178faa1/joiner.onnx",
        "size": 336817,
        "sha": "d406f616736350e2a7df3e39398b78eb2fc1a2ca6973a19d3853fa3227e25b52"
      },
      {
        "url": "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06/resolve/572aaf4e2e0c603c3fc2a574d096e755a178faa1/tokens.txt",
        "size": 6310,
        "sha": "396dbeb5f4858875690716084f54e90d339679d0ba3e6b5b584f3d7589254d2d"
      }
    ]
  },
  "nl": {
    "files": [
      {
        "url": "https://huggingface.co/Banafo/Kroko-ASR/resolve/d45212aeb212dd66083dd22710c9954f40ff8cc1/Kroko-NL-Community-64-L-Streaming-001.data",
        "size": 155839361,
        "sha": "df37f612613d3e18ee339df8a24c196f0990e5889d725ea8160acc8f65504182"
      }
    ]
  },
  "pt": {
    "files": [
      {
        "url": "https://huggingface.co/Banafo/Kroko-ASR/resolve/d45212aeb212dd66083dd22710c9954f40ff8cc1/Kroko-PT-Community-64-L-Streaming-001.data",
        "size": 155839360,
        "sha": "36c4a92f25c9243cbd8f007cfc624b09986debf2919a1e397891e62e063d0e61"
      }
    ]
  }
};
