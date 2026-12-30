# Source acknowledgements

[Green-Agent](https://github.com/w512/Green-Agent) by Nick Blokhin, [MIT](licenses/Green-Agent.txt). Adapted the model/tool loop in agent/loop.py for a bounded Census task, keyword arguments, four explicit tools and host-controlled permissions. Removed the Git root dependency from agent/workspace.py. Reused the workspace tests with formatting changes.

[Streamlit chatbot template](https://github.com/streamlit/chatbot-template), [Apache 2.0](licenses/Streamlit.txt). Adapted the message history, rendering and input flow in app.py. Replaced direct text generation with verified records and added a geography selector, provenance and activity.

The following Git blob IDs identify the exact upstream files used before modification.

| Repository | File | Upstream blob |
| --- | --- | --- |
| w512/Green-Agent | agent/agent.py | `2d78f25e2c298a589013984e9c51c8234e2f01e8` |
| w512/Green-Agent | agent/workspace.py | `bbd0503791ed9169154cb93da1004e0adcbe52e2` |
| w512/Green-Agent | tests/test_workspace.py | `86f149ce25ea59b842f163a9508de77055bd9435` |
| w512/Green-Agent | LICENSE | `c7eeade165d330b448f8d98f39dad6b6ca5b77fc` |
| streamlit/chatbot-template | streamlit_app.py | `1504769175178c3f9712853ad364aea713064cd5` |
| streamlit/chatbot-template | LICENSE | `261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64` |

## Data

[Provided Drive folder](https://drive.google.com/drive/folders/1wwtDRMz5GiY8aOfR5bbXuRM7oslhVWYG). Census of India 2011, Primary Census Abstract, Data Highlights. Original reports credited to the Government of India and the state Directorates of Census Operations. Markdown conversions credited in the original file headers. These files and their derived indexes are included for the private assignment. The software licenses above do not license the source reports. Check redistribution terms before publishing.

| Local file | Original Markdown name | SHA-256 of reference PDF |
| --- | --- | --- |
| sources/karnataka.md | PC11_PCA_Data_Highlights_Karnataka.md | 755a3c289230f908230242165d26c2be072df44a7426030cb296127ac83dcacd |
| sources/mp.md | PCA Data Highlights MP.md | e6ef5f798b5aa8548555163b486329a1cc6bad869a4dbe0b9d145a667b1a7573 |
| sources/odisha.md | PC11_PCA_Data_Highlights_Odisha.md | e381bbd9ecc76b667e5d7882533d33a23f5e31740089603b26c3c33ef1e85081 |

During research I reviewed [census-qa-chatbot](https://github.com/imTheDevil/census-qa-chatbot), [census-insight-agent](https://github.com/rmnvg/census-insight-agent) and [rag-with-citation-verifier](https://github.com/illiabudzinskyi/rag-with-citation-verifier) for architectural and evaluation ideas. No source code from those projects is included.
