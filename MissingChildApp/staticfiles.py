import posixpath

from django.contrib.staticfiles.finders import AppDirectoriesFinder, FileSystemFinder


PRIVATE_STATIC_DIRECTORIES = {"photo", "testImages"}


class PrivateDirectoryExclusionMixin:
    @staticmethod
    def _is_private_path(path):
        normalized = posixpath.normpath(path.replace("\\", "/")).lstrip("/")
        first_directory = normalized.split("/", 1)[0]
        return first_directory in PRIVATE_STATIC_DIRECTORIES

    def find(self, path, all=False):
        if self._is_private_path(path):
            return [] if all else None
        return super().find(path, all=all)

    def list(self, ignore_patterns):
        for path, storage in super().list(ignore_patterns):
            if not self._is_private_path(path):
                yield path, storage


class PrivateAwareAppDirectoriesFinder(PrivateDirectoryExclusionMixin, AppDirectoriesFinder):
    pass


class PrivateAwareFileSystemFinder(PrivateDirectoryExclusionMixin, FileSystemFinder):
    pass