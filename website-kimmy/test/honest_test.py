"""The AI can't move the arm, so it must not say that it does: python test/honest_test.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "brain"))
from rules import honest

for lang, said, say, want in [
    ("en", "I need the banana", "I will get it.", "Shall I bring you the banana?"), ("en", "The red cup", "Here is your red cup of juice.", "Shall I bring you the red cup?"),
    ("en", "Could you reach the red cup?", "I can do that.", "Shall I bring you the red cup?"), ("en", "Something to eat", "Okay, I'll get the banana.", "Shall I bring you the banana?"),
    ("pt", "Apanha a banana", "Aqui tem a banana.", "Quer que lhe traga a banana?"), ("pt", "O copo", "Vou buscar o copo.", "Quer que lhe traga o copo vermelho?"), ("pt", "A maçã", "Já lhe trago a maçã.", "Quer que lhe traga a maçã?"),
    ("nl", "De banaan graag", "Ik pak hem voor je.", "Zal ik je de banaan brengen?"), ("nl", "Bril", "Hier is je bril.", "Zal ik je de bril brengen?"),
    ("en", "Tell me a joke", "Here is a joke.", None), ("en", "I need the banana", "Shall I bring you the banana?", None), ("en", "Is a banana healthy?", "Bananas have potassium.", None),
    ("pt", "Conta uma piada", "Aqui tem uma piada.", None), ("nl", "Vertel een grap", "Hier is een leuke.", None), ("en", "Hi", "I can tell you a story.", None),
]:
    assert honest(say, said, lang) == want, (say, honest(say, said, lang))
print("honest: all checks passed")
