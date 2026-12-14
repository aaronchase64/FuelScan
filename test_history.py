from unittest.mock import patch, Mock
import history
answer = Mock(status_code=200)
answer.json.return_value = [{"date":"2026-12-07","odometer":192876},
                            {"date":"2026-12-07","odometer":192300},
                            {"date":"2026-11-18","odometer":191877}]
with patch("history.requests.get",return_value=answer):
    last=history.latest({"url":"http://test","api_key":"test"},{"id":4})
    assert last == {"date":"2026-12-07","km":192876}
    answer.json.return_value=[]
    assert history.latest({"url":"http://test","api_key":"test"},{"id":4}) is None
    answer.status_code=503
    assert history.latest({"url":"http://test","api_key":"test"},{"id":4}) is None
for km,day,expected in [(193279,"2026-12-14",True),(192876,"2026-12-14",False),
                        (191000,"2026-12-14",False),(193279,"2026-10-10",False),
                        (198000,"2026-12-14",False)]:
    assert bool(history.warning(dict(km=km,date=day),last,1500)) != expected
assert history.warning({},None,1500)
print("History OK")
