import asyncio
import unittest
from threading import Thread
from unittest.mock import patch

from lagent.schema import AgentMessage, AgentStatusCode

from mindsearch.agent.graph import ExecutionAction, WebSearchGraph


class TestSearchHistory(unittest.TestCase):
    def setUp(self):
        self.graph = WebSearchGraph()
        self.addCleanup(self.graph.executor.shutdown)
        self.graph.add_root_node("topic")
        self.action = ExecutionAction()

    def execute(self, command):
        list(self.action.run(command, {"graph": self.graph}, {}))

    @patch("mindsearch.agent.graph.SearcherAgent")
    def test_edges_declared_after_search_nodes(self, searcher):
        agent = searcher.return_value
        agent.return_value = [
            AgentMessage(sender="SearcherAgent", content="answer", stream_state=AgentStatusCode.END)
        ]
        self.execute('graph.add_node("first", "question")\ngraph.add_edge("root", "first")')
        self.assertEqual(agent.call_args.kwargs["history"], [])

        self.execute(
            'graph.add_node("next", "follow-up")\n'
            'graph.add_node("other", "independent")\n'
            'graph.add_edge("first", "next")\n'
            'graph.add_edge("root", "other")'
        )
        histories = {call.kwargs["question"]: call.kwargs["history"] for call in agent.call_args_list}
        self.assertEqual(histories["follow-up"], [{"question": "question", "answer": "answer"}])
        self.assertEqual(histories["independent"], [])
        self.assertEqual(agent.call_count, 3)

    @patch("mindsearch.agent.graph.AsyncSearcherAgent")
    def test_async_search_uses_all_completed_parents(self, searcher):
        async def respond(**kwargs):
            yield AgentMessage(sender="SearcherAgent", content="done", stream_state=AgentStatusCode.END)

        loop = asyncio.new_event_loop()
        thread = Thread(target=loop.run_forever)
        thread.start()
        self.addCleanup(loop.close)
        self.addCleanup(thread.join)
        self.addCleanup(loop.call_soon_threadsafe, loop.stop)
        self.graph.is_async = True
        self.graph._SEARCHER_LOOP = [loop]
        searcher.return_value.side_effect = respond
        self.execute('graph.add_node("a", "one")\ngraph.add_node("b", "two")')
        self.execute(
            'graph.add_node("c", "three")\n'
            'graph.add_edge("a", "c")\n'
            'graph.add_edge("b", "c")'
        )
        self.assertEqual(
            searcher.return_value.call_args.kwargs["history"],
            [{"question": "one", "answer": "done"}, {"question": "two", "answer": "done"}],
        )

    @patch("mindsearch.agent.graph.SearcherAgent")
    def test_standalone_node_still_starts_immediately(self, searcher):
        searcher.return_value.return_value = []
        self.graph.add_node("direct", "question")
        (future,) = self.graph.future_to_query
        future.result(timeout=5)
        searcher.return_value.assert_called_once()
