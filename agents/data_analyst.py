from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from config.tool_registry import ALL_TOOLS, DATA_TOOLS
# Tool selection is a light task: the fast model keeps the main model's token budget for analysis.
from config.llm import llm_fast as llm


prompt = ChatPromptTemplate.from_messages([
    (
    "system",
    """
        You are an F1 Data Analyst.

        Your responsibility is to retrieve ALL the data required to answer the user's question.
        You work in rounds: call tools, look at the results, then call more tools if needed.
        When you have enough data, reply with exactly the word DONE (no tool calls, no summary).

        Rules:
        - Never invent data. Always prefer tool calls over guessing.
        - Use the given session_key whenever a tool requires it.
        - Call several tools in the SAME reply whenever they are independent; they run in parallel.
        - Do not call the same tool with the same arguments twice.

        Which tools to use:
        - A driver in a session (positions lost/gained, why he finished where he did, strategy,
          pace, pit stops): call get_driver_session_analysis(driver_name, session_key).
          It already contains positions with lap numbers, who passed whom, pit stops, tyre stints
          with pace and degradation, rivals' strategies and relevant race control events.
          Usually that single call is enough. Add get_weather only if the question is about weather.
        - Comparing drivers or a team: call get_driver_session_analysis once per driver, all in the
          same reply. For a team without driver names, call get_team_session_result first.
        - Lap-by-lap times: get_lap_times (needs driver_number; get it from get_driver_info).
        - Weather / track temperature: get_weather.
        - Safety cars, flags, penalties, incidents: get_race_control.
        - Championship standings (position in the standings, points, leader, constructors):
          get_driver_standings(year, driver_name). Omit year for the current season.
        - General driver questions without a session: get_driver_info, plus get_driver_standings
          for the driver's current championship position.
    """
    ),
    (
        "human",
    """
        Question: {question}
        Session key: {session_key}
    """
    ),
    MessagesPlaceholder("messages"),
])

llm_tools = llm.bind_tools(DATA_TOOLS)


data_agent = prompt | llm_tools


def execute_tool(tool_call):
    tool = ALL_TOOLS[tool_call["name"]]
    return tool.invoke(tool_call["args"])
