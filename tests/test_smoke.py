import subprocess
import sys
import unittest


class SmokeTest(unittest.TestCase):
    def test_import_does_not_load_gpu_or_model_libraries(self):
        code = """\
import socket, sys
socket.socket = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('network forbidden'))
import aether
assert aether.__version__
assert not any(name.split('.')[0] in {'torch', 'tensorflow', 'transformers', 'llama_cpp', 'cupy'} for name in sys.modules)
"""
        result = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
