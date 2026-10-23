class MissingKeyError(RuntimeError):
    """ 필수 키(LLM_API_KEY)가 없을 때. 화면은 이 경우만 구분해 설정 안내를 보여 준다.
        config.py를 import하다 실패해도 이 클래스는 먼저 import할 수 있게 아무것도 import하지 않는다. """
