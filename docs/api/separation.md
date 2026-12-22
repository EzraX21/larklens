# separation API

模块：`larklens.separation`

## 数据结构

### `SeparationResult`

```python
@dataclass(frozen=True)
class SeparationResult:
    vocals: Path
    accompaniment: Path | None
    backend: str
```

### `VocalSeparator`

```python
class VocalSeparator(ABC):
    name: str

    @classmethod
    @abstractmethod
    def is_available(cls) -> bool: ...

    @abstractmethod
    def separate(self, audio_path: Path, output_dir: Path) -> SeparationResult: ...
```

## 内置后端

### `SpleeterSeparator`

```python
class SpleeterSeparator(VocalSeparator):
    name = "spleeter"

    def __init__(self, model: str = "spleeter:2stems") -> None: ...
```

进程内调用 Spleeter，输出 `vocals.wav` 和 `accompaniment.wav`。依赖 `spleeter`，仅支持 Python `< 3.12`。

### `DemucsSeparator`

```python
class DemucsSeparator(VocalSeparator):
    name = "demucs"

    def __init__(self, model: str = "htdemucs") -> None: ...
```

通过子进程 `python -m demucs.separate -n <model> --two-stems vocals` 调用 Demucs，输出 `vocals.wav` 和 `no_vocals.wav`。

### `PassthroughSeparator`

```python
class PassthroughSeparator(VocalSeparator):
    name = "none"
```

不做分离，原样返回输入音频路径，`accompaniment=None`。

## 注册表与函数

### `SEPARATORS`

```python
SEPARATORS: dict[str, type[VocalSeparator]] = {
    "spleeter": SpleeterSeparator,
    "demucs": DemucsSeparator,
    "none": PassthroughSeparator,
}
```

CLI 的 `--backend` 可选值直接来自这个注册表。

### `AUTO_ORDER`

```python
AUTO_ORDER = ("spleeter", "demucs")
```

`backend="auto"` 时的优先顺序。

### `available_backends()`

```python
def available_backends() -> list[str]: ...
```

返回当前环境可直接使用的后端名称列表。

### `resolve_backend()`

```python
def resolve_backend(backend: str) -> str: ...
```

把请求的后端名解析成实际可用后端名：

- `auto`：按 `AUTO_ORDER` 选择第一个可用后端；都不可用时抛出 `BackendUnavailableError`
- 指定后端：未安装时抛出 `BackendUnavailableError`；未知名称抛出 `ValueError`
- `none`：始终可用

### `separate_vocals()`

```python
def separate_vocals(
    audio_path: str | Path,
    *,
    backend: str = "auto",
    output_dir: str | Path | None = None,
) -> SeparationResult: ...
```

一行调用完成人声分离：

- 音频文件不存在抛出 `FileNotFoundError`
- `output_dir` 默认是音频所在目录下的 `stems/`
- 内部调用 `resolve_backend()` 并实例化对应后端

## 异常

- `BackendUnavailableError`：后端依赖未安装
- `SeparationError`：后端运行失败或未产出人声文件
